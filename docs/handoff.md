# 交接记忆 —— 换 harness / 开新会话先读这份

> **2026-11-30 重写。** 旧版 863 行里有三块已经过时：`§0 历史状态通告（2026-11-16）`、
> `§3.0 0.6.x 与发布流水（2026-11-10 及更早）`、`§3.1 审查线 issue 状态（2026-10）`。
> 它们连同逐日读数一并删除，只值一句「去哪查」：
> `PROGRESS.md`（流水账，**只 grep 不从头读**）、`tasks/TASKMAP.md`（按编号查）、
> `evidence/<批号>/`（长期依据）、`outputs/hole6xx/TRIAGE.md`（洞表原文）。
> 删除前的整份备份在 `.tmp_handoff/handoff.before.md`（本地、未跟踪）。

## 项目大致内容

- 一句话：boardwise 是立创 EDA Pro（EasyEDA Pro）的 AI harness —— 离线设计审查、把发现画回画布、
  从一条 finding 生成并执行局部修改、经本机 bridge 读写活着的编辑器。
- 稳定件三份：[`docs/roadmap.md`](roadmap.md)（当前在哪、版本骨架、五个方向、绘制主线验收锚）、
  [`docs/product-boundary.md`](product-boundary.md)（硬边界、撞车区、独有区）、
  [`tasks/TASKMAP.md`](../tasks/TASKMAP.md)（任务全图，按编号查，不按时间查）。
- 五条能力：① 离线审查（自有规则 + 主机 ERC/DRC + 数据手册闸）② 审查发现画回画布
  ③ 从一条 finding 生成并执行局部修改 ④ 经本机 bridge 读写**活着的**编辑器
  ⑤ 原理图自动绘制（`draw compile → plan → apply → lint`）。
- 仓库 `E:\boardwise`，分支 `main`；GitHub 旧址 `xianyuyijinban/boardwise` **已重定向**到
  `XiangyuYue/boardwise`（`origin` 仍写旧名，要不要改 URL 待岳定）。Python 一律用仓库自己的
  `.venv/Scripts/python.exe`；桥 daemon 默认 `127.0.0.1:61190`。

## 当前状态（2026-12-22 晚 · 分支整合与追平第一枪后最新，覆盖下方 12-16 以前的工作树/发布口径）

> 下方 12-16 至 12-12 各段与 12-07/12-05/11-30 段保留为当时历史记录（含当时“未提交/混合工作树”快照）；最新合入与推送状态以本节为准。

- **版本与 Git 状态**：正式版 `v0.6.8` 已发布（tag `v0.6.8` 在 `8ed670f`）。本地 `main` 已通过真实双亲 merge `c89eb39` 合入本地文档提交 `e2d44a3`（默认 Agent 主导绘图、先分清任务）与 `origin/main` `8ed670f`；此前其余 10 个本地分支已全部包含在 `origin/main` 中。随后依次提交：`127a5e4`（slim 第一刀减负落库，撤自动局部标签第二遍整编）、`a46569f`（离线预览 SourceGlyph 与零线段证据）、`8f7e88e`（owner 架构说明）、`70add0e`（显式小核心 binding 准入）、`e8af7d5`（R8 核心脚分列摆位与附件回流首段移植）。以上 6 笔均已快进推送到 GitHub `origin/main`（`main == origin/main == e8af7d5`），工作树跟踪文件干净（0 修改、0 暂存）。
- **未合入的本地 WIP 分支（刻意不进 `main`）**：`wip/drawapply-carrier-legs-untested`（`439019c`，`_native_carrier_run` delta 2 次变异全绿无因果测试）、`wip/dsh-draw-workflow-unfinished`（`72ab94d`，`boardwise_draw_workflow` DSH 工具 gate 另挂 `tools/pre-execute` listener，vitest 8 个 listener 槽位/工具顺序失败未修）。**已知文档超前尾巴**：本地 `e2d44a3` 合入的 `boardwise-draw` SKILL 与 `docs/draw-agent-quickstart.md` 写了 DSH 首调 `boardwise_draw_workflow`，但该 DSH 工具实现尚未合入 `main`（现有测试不因此红；后续要么补合工具、要么先把文档口径退回当前工具面）。工作树只剩 13 个 `??` 未跟踪临时垃圾条目（未删，改动前全量备份在 `.tmp_main_integrate_backup_1222/`）。
- **第一刀 slim 减负（`127a5e4`）**：`compile()` 对 `_compile_once` 只调用一次，删除 `_auto_local_label_targets`/`_route_bend_count`；测试改用仓库跟踪的 `mcu_synthetic` 夹具后原基线红也转绿。原聚焦 5 文件 **68 passed / 0 failed**，两次独立变异先红、`write_bytes` 按 SHA-256 还原后复绿。
- **追平第一枪 · 显式小核心 binding 准入（`70add0e`）**：`mixed-island` 仅在显式声明核心、无冲突、profile 脚号与声明脚集合精确相等、有非地网且同组有完整二端件相连时允许 1–2 脚小核心绑定；严格 `ic-periphery` 与缺证据拒绝不变。聚焦 **287 passed / 2 skipped**（`focused-7df97e635a`），两次变异先红并还原。合入后 `P01–P07` 在原版全 `circuit-invalid` 的情况下全部 `bind=True, ok=True`。
- **追平第一枪 · R8 摆位/回流增量移植（`e8af7d5`）**：AST 逐函数从 R8 快照剥离纯布局/回流增量（`_place_core_pin_attachments`、`_attachment_rail_stems`、`_attachment_rail_one` 与 `attachment_hosts` 可选 plumbing），未整搬快照、未回滚 slim 与主线座位重试。4 个新测试先红 **21 failed / 2 passed**，移植后 **23 passed**；两次变异先红并还原；16 文件广回归 **298 passed / 2 skipped / 0 failed**（`focused-0fb402da9a`）；doc-claims 钉 1 passed。
- **三关口径与未过边界（重要，不许夸大）**：`hiddenA` 七题在显式声明既有意图 `labelPolicy.highFanout="wire"` 下，生产 `main` 自动出图 `ok=True`、逐脚 exact、无断线、`hard=0`、`gram=0`、0 标签、`bends=1`、`crossings=0`，`geometrySha256` 与 R8 独立视觉 PASS 存档 **7/7 完全相等**，主代理亲眼目检渲染图是干净双轨梯形并联图。**但**：① 七题是同一并联母题变体；② `highFanout="wire"` 是显式输入意图，不是编译器自动推导（默认意图下抽样仍有本地标签与 `disconnected`）；③ 预览是离线诊断简化灰框与非校准文字锚，未做原生符号/文字校准；④ `P07_chain` 虽已自动出候选（`ok=True`），仍有 U1.1→R1.1 下折左绕 U 形（`bends=3`），**视觉未过**；⑤ 归档光耦自动首稿仍 REFUSE（`SIG` 标签 `bbox` 偏离锚点而机器只查锚点、VCC 缺电源旗、PC817 值框贴/压本体）；⑥ MCU 仍因源输入 `BOOT0_N` 脚映射矛盾与电源脚未声明而阻塞，须权威脚映射。未做原生宿主落图回读、真机或 L3 全量。
- **基线红与测试纪律**：`origin/main` 自带基线红（本次已核实 18 个发版 L2 节点 + 2 个 `543h` 节点共 20 个，未跑 L3 不声称全集）。测试一律走 `tools/release_check.py` 分级闸；环境修复只复测失败项和关联用例（`retry-failed`），禁止为过闸放宽断言。完整证据入口：[第一枪报告](../evidence/sch-binding-integrate-1222/REPORT.md)、[整合报告](../evidence/main-integration-1222/REPORT.md)。

## 当前状态（2026-12-12 更新；下面 12-07、12-05 与 11-30 各段是上一版读数，保留为历史）

- **2026-12-16 跨题型泛化新授权**：岳要求利用 `D:\dsh\easyedatool-re-bundle` 的行为逆向资料继续推进，不停在反激，并同步文档。713A 四题匿名化首编全过，并联扰动仅 LDO、光耦通过逐脚回验。713B 窄补丁无候选，生产恢复。713C/D/E 排除文字单根因并确认旗墙属 C4.2，直接证实 C_GEN.1 与 R8.2 异网脚尖同 at `(120,585)`。713F 左移一格后 R8.2 地旗仍无位，136 个单盒负控 0 命中，局部方案停止。713G 四组联合座位均为空，生产构建 0 次，MCU 当前候选族停止；预检只覆盖 parts-only，不能外推全部座位。714A/B 已完成隔离光耦离线覆盖：1 候选、两地两旗独立、37 项回归通过，合并地网及错分成员均先红后恢复绿。下一批转 LDO 新型号或反激分区，当前未通过视觉、安规、真机或任意拓扑验收。证据 [714A/B](../evidence/714a_draw/REPORT.md)。当前未通过视觉、真机或任意拓扑验收。入口 [713A](../evidence/713a_draw/REPORT.md)、[713D](../evidence/713d_draw/REPORT.md)、[713E](../evidence/713e_draw/REPORT.md)、[713F 候选停止](../evidence/713f_draw/CANDIDATE-REPORT.md)。

- **715A LDO 角色归一化已落工作树**：`grammar/ldo.py` 新增局部 `_supply_role_profile`，只把无冲突的 IN/OUT 写成局部 VIN/VOUT，公共角色表不变；068N 固定地证据与别名证据分开。真实 LDO3 使用原始 UUID `b1a0ad60c8f1bde3`，修正键后旧代码 0 候选、新代码 1 候选，9/9 脚、三组导体、hard/grammar 全过。新反例 6 passed，直接邻域 **161 passed / 2 skipped**；IN、OUT 两项独立变异各 **3 failed / 3 passed**，恢复后 6 passed，SHA `1d65a538…67ae0` 一致。未做视觉、真机、全量、提交或发布。复验入口 [报告](../evidence/715a_draw/REPORT.md)、[真实结果](../evidence/715a_draw/real-after.json)、[变异记录](../evidence/715a_draw/mutations.json)。

- **715B 同网重复脚覆盖完成，生产未改**：`tests/test_715a_ldo_supply_aliases.py` 新增 IN+既有 VIN 同 SUPPLY、OUT+既有 VOUT 同 REG 两条。各 1 候选、10/10 已接脚、三组导体、hard/grammar 为空，证据同时含 IN/OUT 别名与 one role, one node；异网拒绝保持。全部 8 条通过，邻域 **163 passed / 2 skipped**。分别移除 IN、OUT 映射均 **5 failed / 3 passed**，新同网用例均参与变红；恢复后 8 passed，SHA `1d65a538…67ae0` 一致。未做视觉、真机、全量、提交或发布。证据 [715B 报告](../evidence/715b_draw/REPORT.md) 与 [变异记录](../evidence/715b_draw/mutations.json)。

- **715C 真实 LDO3 离线视觉 fail**：独立盲读判两电源轨缺旗、网名和电压不可辨，输入来源与外部去向不清，并把 GND/IN 脚号读反。保存的 `LayoutEvidence.grammarFindings` 有两条，`readability.check` 未注入 grammar_checker 时返回空列表，两者已分开，715A 增加 `ADDENDUM-715C.md` 勘误。P44：P1=105/105、P2=GND 1/电源旗 0、P3 最大 excess 20、P4=370×20。生产未改，不端图、不写真机。下一批先解决有依据的电源旗 profile 与轨名，再重编盲读。见 [715C 报告](../evidence/715c_draw/REPORT.md)。

- **715D 补旗后 C 相对最可读但仍 fail**：B（VIN/OUT）与 C（保留 VCC_5V/VCC_3V3 的具名旗）均为 1 候选、9/9 脚、三组导体、saved finding 0。C 的 VCC_5V/VCC_3V3/GND 各 1 旗，输入 5V、输出 3.3V 可由图辨认；但 A/B/C 独立视觉均失败，剩余左侧 IN/GND 走线歧义。P44 最大 excess 30、370×20。夹具别名不冒充新实测，生产未改、不端图。下一批只诊断左侧回流，不再调旗名。见 [715D 报告](../evidence/715d_draw/REPORT.md)。

- **715E 左侧 4× 视觉 pass，整页未验收**：同一 C 布局经独立盲读，U1.1(GND) 可逐段追到底部 GND 横轨，U1.3(IN) 与 C1.1、VCC_5V 同网，支旗与 GND 有可见间隔，IN/GND 无短接。此前小图疑点为分辨率误读，生产与布局未改。下一批只复核同布局的高清整页、右侧器件、R1 与出画去向。见 [715E 报告](../evidence/715e_draw/REPORT.md)。

- **715F 离线整页三关通过**：同一未改 C 布局经独立整页盲读，5V 输入、3.3V 输出、C1/C2 去耦、R1 本地泄放及全部地回路均可追踪，未见穿体、跨网交叉或悬空去向。生产 compile/readability、9/9 逐脚与三组导体、独立整页视觉分别通过，主审另核 S-22。P44 最大 excess 30、370×20。夹具别名不冒充新实测，原生编辑器、真机和其它拓扑未验收。见 [715F 报告](../evidence/715f_draw/REPORT.md)。

- **716A 隔离光耦视觉 fail，未验收**：补 VCC_5V 后 saved finding 0，GND_PRI/GND_SEC 与 12/12 脚保持，三旗各 1。PC817 方框圆点缺内部 LED/光敏管/光箭头，AN excess 140。盲读误称 R2.2=AN、副边无正电源，已校正 R2.2=OPT_OUT、R2.1=VCC_5V，不把误读当拒因。下一批先接有依据的 PC817 原生图元，安规与真机未做。见 [716A 报告](../evidence/716a_draw/REPORT.md)。

- **716B PC817 原生图元使 B 离线三关通过**：A 方框 fail，B 的内部 LED、光敏管、光箭头清楚，支路和交叉项通过；AN 无文字按 S-12 非缺陷，主审 S-22 通过。原生 SHA `e29317ae…`、primitive `edf504493cf779d2`、0°未镜像均核验，生产与布局未改。原生历史捕获不冒充当前实测，安规与真机未做。见 [716B 报告](../evidence/716b_draw/REPORT.md)。

- **717A MCU 密脚视觉 fail，未验收**：补 VCC_3V3 并启用 native-attr 后 saved finding 0，28 已接脚、52 未提及脚，VCC 旗 11、GND 旗 1。独立盲读指出 NC 无显式标记、R2 下拉像电源支路、BOOT0_N excess 350 及 GND 回路未决。源网表证明 R2 是下拉，但不能替代图面阅读。下一批做 R2/去耦地局部高清与 NC 标记复核，生产与原始输入未改。见 [717A 报告](../evidence/717a_draw/REPORT.md)。

- **717B R2/C5 局部 fail，已测得 0.5 单位可视贴线**：R2.1=BOOT0_N、R2.2=GND、C5.1=VCC 分组正确，无电气短接；但 VCC 竖线距 R2 本体右缘 0.5，R2.2/C5.1 相隔 5，4× 下仍像串联支路。零宽盒无穿越、hard 为空，不覆盖实际线宽。下一批只修该间隙，长网与 NC 另留。见 [717B 报告](../evidence/717b_draw/REPORT.md)。

- **717C R2/C5 局部修复 pass，整页仍未验收**：`drawcompiler.py` 普通旗标阶梯新增 2 单位外来本体间距偏好，`_lateral_flag_path` 保证先沿轴直出一个 grid 再横移。C5.1 最终路径 `(125,585)→(125,590)→(145,590)→(145,645)`，最小 gap 4.528；1 候选、28 wired、52 未提及脚、saved/hard 为空。独立视觉本项 pass，关联 focused 90 项通过，两类变异先红恢复。下一步 NC 显式标记，长网与原生另留。见 [717C 报告](../evidence/717c_draw/REPORT.md)。

- **717D NC 合同纠偏，禁止给未提及脚冒充打叉**：原 MCU `CircuitSpec.nc=0`，52 是未提及脚；LayoutPlan 无 NC 字段、write_preview 无 NC 参数、drawapply 无 NO_CONNECT 写入。717A–C 的旧 `nc_count` 由各目录 ERRATUM-717D 解释为 unmentioned，旧文件不改；当前文档已纠偏。下一步先取得显式设计意图，再走 shared model/CLI 集成锁。见 [717D 报告](../evidence/717d_draw/REPORT.md)。

- **717E BOOT0_N 成对标签声明均失败**：default、reserved-auto、reserved-straight 均在 C5.1 VCC 旗处得到 0 候选、7 变体拒绝，未做视觉。标签与旗标通道互相冲突，生产未改，不能宣称自动长网策略完成。下一批只查联合通道选位，不再重试 stub 模式。见 [717E 报告](../evidence/717e_draw/REPORT.md)。

- **717F 显式 BOOT0_N 标签路径三项视觉 pass**：`_lateral_flag_lead` 处理标签带阻挡，`_reserve_local_label_box` 预约 native-attr 真实标签框，local-label 优先 `_pin_direction`。R2.1 竖直 5、U1.12 水平向左 5，旧 U 线消失；C5 gap 4.5，28 wired/52 unmentioned、saved/hard 空。三类变异先红恢复，focused 21+39 通过。自动长网策略、公共地、源网 BOOT0 语义和原生未做。见 [717F 报告](../evidence/717f_draw/REPORT.md)。

- **717G 当前停止态优先于 717F 历史通过**：自动过弯策略、来源审计与短网对照已实现并曾过 191+39 focused；主代理随后实测 C5 横段穿 R2.2 pin wall。`_foreign_pin_lead_walls`/`_lead_hits_pin_wall` 已接入，但显式标签 0 候选、自动回 U 线，当前 SHA `9148DD9B…AC4BFD`，主代理复现 **2 failed, 6 passed**。下一步新增通用合法首段方向/横向行；不得删除 guard 或恢复旧缺陷路径。见 [717G 报告](../evidence/717g_draw/REPORT.md) 与 `current-state.json`。

- **717H 停止/未交付，70 外轴已撤回**：首轮 `(150,655)` 距引脚 70，违反 `FLAG_LEAD_LIMIT=60`，生产已逐字节恢复 `9148DD9B…AC4BFD`。≤60 单行、fits、五腿搜索均无合法候选；主代理 `focused-cb90d1a644` 3 passed，合并 `focused-0db81bdc88` 2 failed, 23 passed。下一步只能做标签预留与 C4/C5 旗框/GND 走线联合选位或局部座位重排，不扩大预算、不删 guard。见 [717H 报告](../evidence/717h_draw/REPORT.md)。

- **717I 局部座位重排通过，717G/F 红项转绿**：`flag-body-on-wire` 拒因定位 branch pin，`_branch_offset_direction` 逐格外移，完整 build/gate 和 `_time_budget_gate` 复用。生产仅将 C5 从 `(125,565)` 移到 `(115,565)`，自动/显式均 1 候选，旗距 10、pin-wall 0、R2 gap 4.5277；独立视觉四项 pass。主代理 focused 36 项通过，M1/M2 先红，恢复后 11 项通过。后续以未见拓扑/声明扰动验证，不再以参考模板当泛化。见 [717I 报告](../evidence/717i_draw/REPORT.md)。

- **717J 机制借鉴与架构边界已写清**：竞品可借鉴关系推导、首次适配、成功登记和局部回退；没有证据证明全局联合求解或文字进入碰撞。新机制只作 `_Placement`/`_Variant` 来源，复用 Boardwise 的 LayoutPlan、独立 gate、逐脚、真实文字包络和审计回退，不搬第三方模型。下一批 717K 已预注册非 MCU R/C 四输入，验预约因果、真实字形宽度、三成员标签、P44与生产变异，不再按图片调图。见 [机制对照](../evidence/717j_draw/MECHANISM-MAP.md) 与 [试验预注册](../evidence/717j_draw/NEXT-EXPERIMENT.md)。

- **717K-K6B HOST_OUT 单项通过，K6C 转 T3 native-off-carrier**：`render_svg` 可选消费真实 `delivery_wires`，缺省与 K5 逐字节一致；T0/T1 的 HOST_OUT 短桩和 name-row 已显示，主 focused **126 passed**。丢线变异 **6 failed, 120 passed**，忽略 name-row **4 failed, 119 passed, 3 errors**，恢复分别 **6/7 passed** 且 SHA 一致。局部独立视觉两臂均 PASS，仅关闭 HOST_OUT。下一批只处理 T3 在 `module_plan` 中 OUT 名字离载体的拒绝，K5 的 GND、支路、S-22、小蓝标和原生/全量仍未做。见 [K6B 主审](../evidence/717k_draw/K6B-MAIN-REVIEW.md)。

- **0.6.6 绘制线发布基线**：本批只纳入绘制功能与必要 shared/CLI 支撑，审查报告消费、公开 netlist/render 命令和 701 的 DSH 改动不在本批。多 group assembler 已有两组 LDO/四子岛合成回归与单组几何锚，任意组数/拓扑/CBB/真机视觉不承诺；part-first 偶数步链具名拒绝，decap 首个共享脚的 `sign` 未初始化崩溃已修。内部 `lcedaapply` 的身份、属性、脚数、baseline、runner unknown 与 PNG 校验经六缝审计加固；声明 baseline 因官方 geometry 与 bridge census 不兼容而具名 `UNVERIFIED_BASELINE`，只有空 baseline 离线计划可继续，value 写入具名 `NOT_IMPLEMENTED`。最终 Python 全量 **15979 passed / 113 skipped / 1 xfailed**，候选聚焦 **897 passed / 6 skipped**，Connector **983**、DSH **279/1 skipped**、Rust 全绿；六缝报告在 `outputs/hole066/s1…s6`。下一步是统一官方 geometry 与 census、另批决定内部写传输的公开入口，不把这些边界写成通用能力。

- **2026-12-09 P7 原生落图交接**：test V4 新 P7（`f22507d3d27273da`，A2、95 件）已完成落图、保存、原生渲染和逐脚对账：离线 68/68 网、21/21 NC、shorts 0，原生映射 274 脚/68 网一致且错网负控有效；但独立布局视觉 **fail**，原生 DRC 还有 303 个 warning 组，native symbol art 未验收，**不得写成通过或交付**。真实拒因是 U101 压字、C101/C113 串联错觉、竖排网名、JP/VR/连接器压脚及 S-22 出线，不是继续调岛框能掩盖的。七条新坑在 `docs/pits.md` 54–60，操作清单在 `docs/draw.md`「Native-apply reconciliation and visual acceptance」，绘制线硬纪律在 `boardwise-draw` §5C；失败证据 `evidence/doorlock-a2-engineered/native-v2/`。下一批先修原生文字/旗标/出线，不盲目扩新页。
- **2026-12-09 十月先例复核**：`PROGRESS.md` 已证明模板＋约束＋硬闸不是新答案——111/111a draw lint、112 正交避障、113–121 反激语法与求解器、134/136/137 标签与布线代价、163/168 闸门、173/175/178/180 地族全部做过；反激整页 `0 candidates`（121b 暂停）、golden 仅 49→47、`place_power` 地旗同形。不得再向岳推荐同名或换皮路线。Boardwise 当前可复用的是审查、证据、受控局部修复与人工认可块的 reference-replay；新的自动整页必须逐案批准并带新证据，不宣称泛化。详见 `docs/pits.md` 60 与 `docs/product-boundary.md` 的 2026-12-09 边界注记。
- **2026-12-07 主通道口径（覆盖下面 12-05 的 ③ 与下一步 2 的旧说法）**：岳当天决定
  **官方 LCEDA CLI 为主通道**，bridge/API 兼容回退，离线解析与判断层不变、写仍
  预览→授权→回读。命令面 `boardwise lceda status | preflight | drc | netlist | render` 已接顶层 CLI；
  正常标签宿主的未发布 exe + 官方 `4.1.123` 下，直接 CLI 已验 `status`
  （`runtimeVerified=true`）、`test V4` 的 `b6fbe5be75b71b39` 页 preflight complete
  与 **26 条原生 warn**（退出 0 ≠ 干净）。真实 DSH 三工具调用也已验：当前
  `d87d88fe7344edee` 页 preflight complete、原生 schematic DRC 为 0 项，只限该页。
  同一 PCB `260f9f1388330f3c` 的 cached 为 1 条网表不一致，fresh + groups 为 0 项，
  两份 `checkedAt` 并列保留。**三项消费也已验**（2026-12-07，同一真实宿主）：
  `boardwise_lceda_netlist` 38,563 B / 2,792 行 Protel2、`boardwise_lceda_render` 原生 PNG
  281,796 B / 1191×846（SHA `82C1639B…C1E750`，视觉非空）、
  `boardwise_review_official_evidence` 把 capture 合并进 `report.officialCli` 且
  `boardwise_review_read` 支持 `section=officialCli`（`VERDICT_FIELDS_CHANGED=[]`）——
  当时插件 23 个工具；报告仍 `incomplete`/76 ERROR，不写 clean/可投板。
  `E:\boardwise` 树内 exe 是 Low 完整性，注定失败，验收必须用正常标签位置或用户 Medium
  会话启动的 exe。证据 `evidence/lceda-cli-netlist/PCB1-ACCEPTANCE.md`、
  `evidence/lceda-cli-render/PCB1-ACCEPTANCE.md`、`evidence/lceda-cli-review/REAL-ACCEPTANCE.md`、
  `evidence/lceda-cli-review/REAL-DSH.md`、`evidence/lceda-cli-review/DOCS-REPORT.md`、
  `evidence/lceda-cli-dsh/REAL-CALL.md`、`evidence/lceda-cli-dsh/PCB-ACCEPTANCE.md`、
  `evidence/lceda-cli-transport/MEDIUM-ACCEPTANCE.md`、`evidence/lceda-cli-console-recon/REPORT.md`、
  `evidence/lceda-cli-docs/REPORT.md`。
- **2026-12-13 审查线**：审查线在主仓 `main` 开发，旧 `.tmp_review_line` 只标废弃不回收。
  render P1/P2 已完成真实 CLI/DSH；P3a 以真实 OS 子进程验证 >8 MiB 传输，生产零改动，
  **真实宿主 >8 MiB 未实测**。P3b 已真实复现检查点 deny，经 initial receipt `seq=1461`
  放行后显式 bridge exit 0：9 页+3 PCB、焦点恢复 P16、只有 evidence 改变，verdict 不变。
  P4 的 701–706 已串行复验；706 视图补丁按 hunk 集成，主代理变异与 706 回放完成。
  证据 `evidence/lceda-cli-review-render/`、`evidence/lceda-cli-large-response/`、
  `evidence/lceda-cli-bridge-fallback/`、`evidence/lceda-cli-p3p4/INTEGRATION.md`。
  四线实际结果：Python **211 failed / 15986 passed**，connector **983**，DSH
  **360 passed / 8 failed / 1 skipped**（typecheck/build 过），Rust **392/4 ignored**。
  207 个 Python 红是旧 Rust 0.6.5 二进制与包 0.6.6 的握手拒绝，4 个是绘制引擎/工具面与
  POSIX 环境；DSH 8 红是绘制 workflow 注册/gate 影响面。**本批无新红，但发布未通过**，
  其他线红项由 owner 处置，不陪跑。全工具同源 review_read、真实宿主大响应、其他页/布局、
  多板/CBB/逐脚仍未覆盖。P2 原报告未最终签 receipt；P3b 的 initial 不冒充最终交付。
  插件变更只在会话边界做；`pnpm-lock.yaml` 等依赖事故痕迹仍未清理，不写成已清理。
  大工程 checkup 与提交前挖洞同日收口：B01–B11 与 DSH 参数透传验收完成，**B12 暂缓、
  B13 未做、B14 只有一次 82.752 s 受控重连（重连 ≠ 续跑，真实宿主 resume 未验）**；
  decap 9.12→3.75 s 约 59%，**80% 门槛未达**。四个挖洞（KiCad 组合身份、review-read
  覆盖 run-state、superseded 证据、DSH 参数保真）加官方路径 sentinel 17→22 已修，聚焦
  341 / Rust 636 / sentinel 9。终轮四线 Python 3 failed/16356 passed/21 skipped/1 xfailed、
  connector 983、DSH 372/8/1、Rust 全过；**集成验收完成、未发布**。路由：任务书
  [`tasks/large_project_checkup_plan.md`](../tasks/large_project_checkup_plan.md)、挖洞与复验
  [`evidence/review-preflight/main-triage.md`](../evidence/review-preflight/main-triage.md)，
  P3/P4 见 [`evidence/lceda-cli-p3p4/INTEGRATION.md`](../evidence/lceda-cli-p3p4/INTEGRATION.md)。
- **2026-12-05 现状**：**HEAD 仍是 `d2626046`，工作树是混合未提交**——本轮的文档同步
  （`docs/roadmap.md`、`docs/architecture.md`、`docs/draw-agent-assets.md`、`docs/handoff.md`、
  `tasks/TASKMAP.md`、`tests/test_doc_claims.py`）与绘制线 700AN 规则批、官方 LCEDA CLI
  adapter 批（`src/boardwise/lceda_cli.py`、`tests/test_lceda_cli_adapter.py`）混在一起。
  备份在 `.tmp_doc_sync_20261205/backup/`；**不得 `git restore`、不得整树提交**。
- **三条线当前落点（2026-12-05）**：① 绘制线当前优先修 Test V4 反激的可读性。P11 的五岛候选通过离线编译，四岛合并试验仍受阻，现场 P11 保留原状。700AN 的跨岛零铜规则及两张视觉判废的 RC 候选留作相邻回归，RC 后续归 700AO。[绘制线派单和验收](../tasks/draw-line.md)
  ② 插件线——本机装了 `boardwise-dsh 0.6.5-beta.700an.2`（绑定独立后端，**未发布、未 apply、
  未视觉通过**，见 [`tasks/700ap_dsh_beta.md`](../tasks/700ap_dsh_beta.md)）；
  ③ 官方 LCEDA CLI——**主通道口径（2026-12-07）**：封闭只读 adapter + 顶层
  `lceda status | preflight | drc | netlist | render`；直接 CLI 的 `b6fbe5be75b71b39` 页为 26 warn，
  真实 DSH 的 `d87d88fe7344edee` 原理图页为 0 项；PCB `260f9f1388330f3c`
  cached 为 1 条、fresh + groups 为 0 项，两个 `checkedAt` 不混写；netlist/render/review
  消费三项均已验（见顶部 2026-12-07 段、`evidence/lceda-cli-netlist/PCB1-ACCEPTANCE.md`、
  `evidence/lceda-cli-render/PCB1-ACCEPTANCE.md`、`evidence/lceda-cli-review/REAL-DSH.md`）。
- **`origin/main` = `68cb477`**（审查线的 4 笔已由他们推送）；本线今天 11 笔推到了 `b7162d8`
  （`9a41a58`…`b7162d8`）。**本地 HEAD 比远端多 1 笔，就是这份文档更新本身，未推。**
- **绘制/修复线 2026-11-30 收口**（岳当天三条指令）：636B-02 删掉零读者的 `derive_archipelago_ports`
  （`9a41a58`）；639/640/643 的**共享半段 18 条**修完（`cb40726`/`8295167`/`46782db`/`31a1a07`/`a34fb34`）；
  691 留下的 `test_145d` 回归只改夹具修掉（`be8dc75`）；本线域收尾三笔 `633A-06`/`636A-03b`/`632A-05`
  （`882e893`/`21e87b8`/`761aaa0`）。**本线域的洞到此收口**，只剩三条要扩模型（见下节）。
- **逐批读数与行为变化声明**：`evidence/FIXLINE/WAVE-639.md`；总账 `evidence/FIXLINE/README.md`
  （§1 已签收、§3 仍开、§6.2 全目录闸）；交付报告 `evidence/FIXLINE/DELIVERY.md` §F–I。
- **全目录闸跑了两遍**（`-n 4 --dist loadfile`，带 `--durations` 与 junitxml）：
  第一遍 `23 failed, 14706 passed, 23 skipped, 2 xfailed, 4 errors`（24:37）；
  691b 之后第二遍 `13 failed, 14720 passed, 23 skipped, 2 xfailed`（29:09）。
  两遍 junit 逐条对表：**已修 14**（全是 `test_145d`）、**新红 0**、**仍红 13**（本批开始前就红）。
  13 条里 12 条已归因（`pcbreview.py`/`cli.py`/`dsh-plugin/` 的未提交改动、posix 执行位在 Windows、
  `test_perf02a`、`test_534`），第 13 条 `test_draw_plan_saved_page` **归因未定**——只证明与本轮无关
  （回勾：源文件换回 HEAD 版它照样红），留待其 owner。
- **工作树已是混合未提交（2026-12-05 更正上一版「很干净」的读数）**：除上面 11-30 段列的
  `PROGRESS.md`/`TASKMAP.md`（审查线）与环境产物，还有绘制线的 700AN 规则改动、LCEDA CLI
  adapter 与其聚焦测试、本轮六份文档。**仍然：不要 `git restore`、不要整树提交、不要把别人的
  未提交改动当既存红去陪跑**；同一议题的 `test_doc_claims.py` 若红在别线 hunk 上，原样披露。

## 三条线现在在哪

| 线 | 当前落点 | 入口 |
|---|---|---|
| **审查线** | 实板反馈修复循环；GitHub issue 由提出人自己关，我们只 comment「待验证」 | [`tasks/review-line.md`](../tasks/review-line.md) |
| **绘制线** | Test V4 优先验反激功率与反馈是否能顺线读通；历史缺陷按 `outputs/hole6xx/TRIAGE.md` 查 | [Agent 绘制速查](draw-agent-quickstart.md) · [任务与验收](../tasks/draw-line.md) |
| **插件线** | `dsh-plugin/` 与外部版本同号（0.6.x）；TS 侧不实现任何审查逻辑 | `dsh-plugin/README.md` |
| **迁移线** | Kimi Code → dsh；方案在仓库外 `C:\Users\xiangyu\.kbw-dsh-migration\migration-to-dsh.md` | 本文件 §还没定的 |

版本骨架见 [`docs/roadmap.md`](roadmap.md)：0.6.1 已于 2026-11-10 发布（tag `9ffeb3b`），
daemon/connector 只要求 major.minor 系列同步、补丁号独立。

## 各线下一步

**绘制缺陷的历史交接（2026-11-30）**
1. **本线域的洞已收口（2026-11-30 核实）**。`636A-03`（`97c2f13` + `21e87b8`）、`636A-04`（`7b7eb26`）、
   `633A-06`（`882e893`）、`632A-05`（`761aaa0`），以及 `634A-01/02/05/07`、`635A-01`、`633A-04`、
   `642A-02`、`632A-02`、`645-B-04` —— 逐条到 HEAD 上验过，**全部已修**（每条的文件:行或提交在
   `evidence/FIXLINE/`）。**别再拿旧清单开工。**
2. **只剩两条要扩模型，需岳点头**：
   - `628A-02`：母线仍按 net-id 序被辅助绕组抢；真判要「同绕组配对」判据，而 `CircuitSpec`
     不记绕组分界 ⇒ 要扩 shared 合同（走集成锁），不是一批能扫掉的。
   - `626A-03`：`ROLES` 词表未扩（「无角色可绑」的披露已加，`f13c0ac`/`4ca243d`）；真修会改图。
3. **`H639B-2` 的 `straight` 半条**：今天的 `TrackSegment` 没有这个字段（ARC 记录不进图），
   要做先扩 parser/geometry。
4. **10 条 `review` 域的洞（`643A-1…9`、`640A-N2`）不归本线**——岳 2026-11-30 明示「审查线有人做」。
4. 改 `drawcompiler.py` / `pagecompiler.py` 之后**必须重录引擎证据**（命令见 §怎么干活）。

**共享平台**：改动一律走 [`tasks/shared-platform.md`](../tasks/shared-platform.md) 的集成锁——
单独成批、写清调用方与回退、至少验证两个消费者的等价性。

**2026-12-13 的当前派单**

1. **Test V4 反激**。四岛试验已将输出电容 C11.1 接到分压电阻 R7.1。先处理 SEC_SW 穿 C11 和 LED_K 穿 R7，同时核对 C11、R8 的值行。逐岛通过后，再检查 `sense` 和 `compensation` 的同页摆位。五岛版的盲读、四岛版的拒绝和后续三轮排期均从绘制线任务入口查。[实测对照](../evidence/draw-sample-review/REPORT.md) · [四轮计划](../tasks/draw-line.md)
   RC 的 FILT 断头标签和 C1 引脚出线另有复现与后续任务。[700AO](../tasks/700ao_rc_internal_port_labels.md)
2. **官方 LCEDA CLI 是主通道**（岳 2026-12-07 裁；`tasks/lceda_cli_transport.md`、
   `tasks/lceda_cli_session_preflight.md`）：render P1/P2、受控大响应 P3a、真实检查点后
   bridge P3b 和 701–706 P4 均已完成，证据总入口为
   `evidence/lceda-cli-p3p4/INTEGRATION.md`。下一步先由各 owner 处置旧 Rust 二进制混版、
   绘制注册/gate/引擎哈希与 POSIX 环境红项，再做发布验收；本批不代替他们修红。
   新批才可处理真实宿主 >8 MiB、全工具同源 review_read、其他页/归档布局，不把受控大响应
   写成宿主已支持，也不扩成多板/CBB/逐脚通过。[迁移验收](../tasks/lceda_cli_netlist_file.md)、
   [多页选图](../tasks/lceda_cli_render_zip.md)。多 session 显式选择，不自动 open/stop/close/
   abort/mode switch/切页，不跑任意 JS；bridge 只显式回退，不替代离线模型或 verdict。
   插件变更只在会话边界做，改完用全新顶层会话。
3. **本机 beta 不是发布**：`boardwise-dsh 0.6.5-beta.700an.2` 的读数与边界在
   [`tasks/700ap_dsh_beta.md`](../tasks/700ap_dsh_beta.md)。发版按下述分级验收，仍由岳决定。

## 先读哪几份（入口路由）

| 什么时候 | 读哪份 |
|---|---|
| 动手之前（任何一次） | [`AGENTS.md`](../AGENTS.md)——红线 + 项目地图；**dsh 原生自动读它** |
| 审查 SOP（何时加载 / 闭环 / R1–R3 / 坑表 / 命令面） | `.kimi-code/skills/boardwise/SKILL.md` 与 `.agents/skills/boardwise/SKILL.md`，**逐字节相同的两份**，`test_doc_claims` 盯着 |
| 绘制线专项裁决（分岛/合岛、成对支路、机器闸与视觉闸分工） | 同目录的 `boardwise-draw/SKILL.md`（也是两份同步） |
| 现在在哪 / 版本骨架 / 方向 | [`docs/roadmap.md`](roadmap.md)（**稳定层**） |
| 做什么、不做什么 | [`docs/product-boundary.md`](product-boundary.md) |
| **V3 / V4 边界（唯一口径）** | [`docs/v3-v4-boundary.md`](v3-v4-boundary.md) |
| 任务全图（编号 / 状态 / 证据） | [`tasks/TASKMAP.md`](../tasks/TASKMAP.md) |
| 下一版排期 | [`tasks/SCHEDULE.md`](../tasks/SCHEDULE.md) |
| 查历史细节 | `PROGRESS.md`——**不要从头读**，只在需要时 grep |

深水区各自的权威件：审查操作细节 [`docs/review-sop.md`](review-sop.md)｜画法
[`docs/draw.md`](draw.md)｜桥协议全表 [`docs/bridge.md`](bridge.md)｜真机坑全表
[`docs/pits.md`](pits.md)｜测试与保密闸地图 [`docs/testing-doctrine.md`](testing-doctrine.md)｜
画法风格规格 [`docs/schematic-style-spec.md`](schematic-style-spec.md)。

## 铁律索引（为什么、怎么做都在权威件里，这里只指路）

| 铁律 | 权威件 |
|---|---|
| 不动 git（commit/add/checkout/restore/push 逐次经岳点头）；**删除一律进回收站**（禁 `rm`/`rm -f`/`unlink`，临时目录/变异备份也没有例外） | `AGENTS.md` §红线；SKILL.md §7（Windows 原生通道写法） |
| 真机写操作前：**R1 身份判定**（`doc.list` 焦点工程名与任务书**逐字一致**）/ **R2 事故申报**（证据不足只许报「异常待裁」）/ **R3 找不到 ≠ 已清** | SKILL.md §4；`tasks/012-basic-experience.md` |
| 只碰任务书**逐字点名**的测试工程；真实工程是禁地（`CH340G.eprj2` 等一律不许写） | SKILL.md §4 |
| 工程容器文件（`.epro2/.eprj2/.eprj3/.epru/.esch/.epcb`）**永不入库**，派生副本同罪 | SKILL.md §4 R4；`tools/check_repo_hygiene.py` |
| 公开产物里公司板只用 `PCB1/PCB2/PCB3` 匿名代号 | SKILL.md §4 R4b |
| **绘图交付三关**：`ok=True` 自审闸 → 连通回验 → 视觉自审，缺一关不许端 | `docs/schematic-style-spec.md`；`boardwise-draw/SKILL.md` |
| 文档里 load-bearing 的声明必须**机器可验**（文案不许跑赢数据） | SKILL.md §7；`tests/test_doc_claims.py` |
| 普通补丁默认 L2，L3 须明确授权，何时发由岳定 | [分级发布规则](testing-doctrine.md#发布闸)、`docs/roadmap.md` §1 |
| 新增 bridge 动作三处同步（`protocol.py` 目录 + connector handler + `docs/bridge.md` §4） | SKILL.md §7 |

## 怎么干活

**接手先看 `tools/release_check.py report`**，从原候选目录读取历史。以下以流程工具自身为例。

```bash
.venv/Scripts/python.exe tools/release_check.py report
.venv/Scripts/python.exe tools/release_check.py focused tests/test_release_check.py
```

- `--basetemp` 一个字都不能省（Windows 上否则汇总行被吞、假 exit 1）；单 run 上限 6——
  `-n auto` 打满主机被岳叫停过，`--dist load` 会把同文件的测试对拆到不同 worker；
  多前场并行时各用各的 `.tmp_pt_<批名>`。
- L0 `quick` 点名直接用例，L1 `focused` 做关联回归和必要变异，L2 `release` 做补丁验证，
  L3 `full` 需明确授权。环境修复只复测失败项和关联用例，用 `retry-failed <轮次>`，
  无节点时点名组件或文件。原始失败保留，不能用 L1 覆盖 L3。同版再次全量须岳逐次明确批准。
  **闸的范围按调用图算，不按「本批改了哪些文件」算**——2026-11-30 的教训：
  固定 149 文件子集漏掉了 `test_145d`，691 的行为改动因此一直没被发现。
- **引擎证据三连**（改 `drawcompiler.py`/`placement.py`/`pagecompiler.py` 之后）：
  `evidence/548P126/replay/replay.py` → `.tmp_631b/refresh_provenance.py` →
  `test_620a_replay_engine_current` + `test_618_p126_provenance`（应 7 passed）。
- **在 dsh 里跑测试**：pwsh 工具给子进程套受限令牌 ⇒ basetemp 只能落工作区；
  `BOARDWISE_HOME=<工作区内路径>` 可救进程闸的槽文件；`tests/test_193_secrecy_hooks.py`
  在本机会转 skip（环境红，不是代码回归）。
- **子代理纪律**：一批一个缺口 / 一个文件域，串行小批，半小时内交卷；整机全量并发槽只有 2；
  探针单进程；长命令带 timeout；交卷前收干净自己起的 daemon 与后台任务。
  派单必须写全六节（前因后果 / 树状态 / 文件域与禁触 / 交付与变异 / 纪律红线 / 预算与格式）。
- **证据与目录惯例**：长期依据 `evidence/<批号>/`，可重跑产物 `outputs/review/<批号>/`，
  一次性探针 `.tmp_<批号>/`，pytest 用独立 `.tmp_pt_<批号>`；`evidence/`、`outputs/`、
  `.tmp_*` 默认 gitignore，**未跟踪/ignored 不等于可回收**。
- **变异验证 ≥2**：`cp` 备份 + `sha256` 还原，**禁用 `git checkout --`/`git restore`**（它拉回
  HEAD，会把别人未提交的改动整个冲掉）；append 落盘后立刻 `grep -c` 独立计数防双执行。

## 还没定的（换会话 / 换 harness 时别自作主张）

- **E: 盘三项待岳拍板**：`E:\boardwise-sources-backup-20261015`（21MB，与 `blocklib/sources/`
  逐字节冗余）、两个 mirror（10-15 历史清洗前旧历史的**唯一**副本，共 85MB）、11 个注册旧实验
  worktree（约 1.2GB，均有未提交或独有证据）。**当前无安全回收项**，逐批归档裁定，
  不按旧写法直接 `git worktree remove`。
- **迁移方案 §5 的 Q1–Q14 全部待岳裁**：主代理载体（Web / Desktop / headless）、`DSH_HOME`
  要不要做一次性 pnpm 重链、子代理模型接不接第三方网关、cron 怎么接、阶段 2 做哪几个 layer。
  方案里的【推断】不是裁决。
- **地网旗标降级的电源类问题待岳裁**：`_label_fallback` 现在只对 gnd 类改旗标；power 类
  （如 `HVDC`/`SEC_12V`）仍按 520E 落网络标签——岳的 520E 与 530A 两条裁定在这里冲突。
- **`origin` 的 URL 是不是改成 `XiangyuYue/boardwise`**：旧地址仍重定向，改了更干净，但这是
  仓库级改动，等岳发话。
- **版本**：`v0.6.1` 已发；`v0.6.x` 起做 V4 适配。发版节奏与阻塞项见
  `docs/roadmap.md` 与 `tasks/SCHEDULE.md`，别在这里抄第二份。
