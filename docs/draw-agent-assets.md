# 绘制线资产架构与复用清单

> **用途**：这是绘制线后续开发的**复用入口和资产边界**，不是新一轮自动布局路线。
> 开工先读本文，再决定是否需要新工具；能复用就不新写。新增/修改命令、合同、动作、
> 检查规则或证据时，必须同步更新本文和 `tests/test_doc_claims.py` 的对应声明钉。
> **当前路线（岳 2026-12-29 更新）**：**绘制对标 EasyEdaTool（`D:/dsh/pcbclitool-re`），按声明式设计离线生成 `.eprj3` 路线发展绘制线**。
> 旧链边界档案：编译器不替 agent 决定最终布局，也不以全局最优为目标（已按 2026-12-29 裁冻结待砍重做）；下文盘点仅作历史接口与基础件参考。

### 0.6.8 轻量绘制与局部修改

**显式小核心**　`mixed-island` 仅在当前模块明确指定核心、声明不冲突、核心脚表与符号完全一致，且同组有完整二端件通过非地网相连时，才允许以一脚或两脚器件为核心。`ic-periphery` 和结构推断不变。证据不足仍拒绝；不补脚、不推定器件用途，不保证布局可读。回归见 `tests/test_explicit_host.py`。

**直接接地附件**　单个完整 `mixed-island` 模块显式指定核心，其余均为自由二端件，一端经信号网直挂唯一的水平核心脚，另一端接核心未用的地网时，按核心脚的实际位置分侧列排，同脚按模块声明顺序追加，以现有 `lane` 为排距下限。锁点、显式 `freeParts`、归属不全或摆位冲突时不接管。仅对实际排入的本地实线网尝试留出一格再折弯；直连不拆段，既有标签及指定通道不改。要全程实线请声明 `labelPolicy.highFanout=wire`，地旗仍按原策略布置。未覆盖串联、供电去耦和整页布局。见 `tests/test_firstdraft_shelf.py`、`tests/test_attachment_stems.py`。

**附件回流直出**　非原生排字下，若多脚地网全部属于已排入的附件，则按实际脚向预留一格，再接既有干线和地旗。按距离形成的簇保留原成员，已声明的分旗仍由原有策略处理。首段遇阻不作部分移动；未入列、原生接地轨、其他电源网及指定布线通道不走此分支。回归：`tests/test_attachment_returns.py`。

**正对脚的排字避让**　已入列的本地二脚信号实线，若脚尖水平正对且中间没有器身、引脚线或异网脚阻挡，自由排字时为两脚间的直线留空。只约束排字，不预画走线；原生排字、标签、分离端点、分簇和指定通道不适用。最终是否直连仍由原布线器及检查器决定。回归：`tests/test_attachment_corridor.py`。

**713A 跨题型泛化基线**　`evidence/713a_draw/probe.py` 在四题上只匿名化位号和网名，`parallel_probe.py` 各新增一条并联两端支路，均复用生产 `draw compile` 与 `readability`。前者四题首编全过，后者只有 LDO、光耦通过逐脚回验。探针不是第二套布局器，成功也不代表视觉通过。MCU 通用修复归 713B，反激分区问题另批。逆向资料只提供可证伪行为关系，不提供可复制的通用寻路器。

**713C–F 新增支路阻挡证据**　`evidence/713c_draw/probe.py` 枚举 U7.16 旗位，`evidence/713d_draw/probe.py` 使用有效 native-attr 前后对照，`evidence/713e_draw/probe_owner.py` 追踪落旗归属，`evidence/713f_draw/repro.py` 直接复算异网脚尖。当前因果样本为 C_GEN.1(VCC_3V3) 与 R8.2(GND) 同 at `(120,585)`。这些脚本只做只读诊断，不是替代布局器或已通过修复。后续只复用现有 `_place`、局部队列和 `_build_one_variant`，不得从旗墙症状另起一套算法。

**714A/B 隔离光耦回归**　`tests/test_714b_isolated_opto.py` 复用 068G 自包含光耦符号，把 U7.2 的原边地与 U7.3/C4.2/R9.2 的副边地分开，真实编译并检查两组及两枚地旗。共地对照必须同组，隔离对照必须异组。`evidence/714a_draw/mutations.py` 以合并地网和错分成员证伪测试。当前只证明该隔离拓扑的离线分组能力，不代表视觉隔离、安规距离或真机通过。

**715A LDO 的 IN/OUT 角色归一化**　`engines/grammar/ldo.py::_supply_role_profile` 在局部 profile 副本中把无冲突的 IN→VIN、OUT→VOUT；不改公共角色表、不覆盖显式冲突角色，别名与既有 VIN/VOUT 分落异网仍由 `role_pins_connected` 拒绝。固定地 `_fixed_ground_profile` 与别名证据分别记录。`tests/test_715a_ldo_supply_aliases.py` 覆盖 IN/OUT 与原 VIN/VOUT 正例、两种异网冲突、缺地和显式角色冲突。真实 LDO3 以原始 UUID 键复验为 1 候选、9/9 脚、三组导体、hard/grammar 为空；邻域 161 passed / 2 skipped，两项映射移除变异各 3 failed，恢复后 6 passed 且 SHA 一致。证据见 `evidence/715a_draw/REPORT.md`。只声明 LDO 局部离线能力，不扩成其它文法、视觉或真机通过。

**715B 别名与既有同名脚同网**　`tests/test_715a_ldo_supply_aliases.py` 新增 IN+既有 VIN 同 SUPPLY、OUT+既有 VOUT 同 REG 两条真实编译，均 1 候选、10/10 已接脚、三组导体、hard/grammar 为空；证据同时含 IN/OUT 别名和 one role, one node，异网仍拒绝。全部 8 条通过，邻域 163 passed / 2 skipped；IN、OUT 两项变异各 5 failed / 3 passed，新同网用例均变红，恢复后 8 passed 且 SHA 一致。生产未改，证据见 `evidence/715b_draw/REPORT.md`。只关闭该离线合同覆盖，不代表其它 LDO、视觉或真机通过。

**715C 真实 LDO3 离线视觉 fail**　`evidence/715c_draw/render.py` 用生产 LayoutPlan/svgpreview 和 Qt 生成匿名图，`layout-review.json` 分列 P44 与保存/checker 证据。独立 `blind_reply.txt` 判两电源轨缺旗、网名和电压不可辨，输入来源与外部去向不清，并将 GND/IN 脚号读反。P2 为 GND 1、VCC_5V/3V3 0，P1=105/105、最大 excess 20、P4=370×20。保存的两条 finding 与 checker 空列表不得混写，715A 勘误在 `evidence/715a_draw/ADDENDUM-715C.md`。生产未改，不端图、不写真机。

**715D 补旗 A/B/C 对照**　`evidence/715d_draw/prepare.py` 分别验证 VIN/OUT 与保留 VCC_5V/VCC_3V3 的具名旗。B/C 均 1 候选、9/9 脚、三组导体、saved finding 0，C 的三旗各 1，轨名和电压最清楚；独立 `blind-abc-reply.txt` 仍判全部 fail，剩余左侧 IN/GND 走线歧义。夹具别名只作离线诊断，不冒充新实测。生产未改，不端图；下一批只诊断左侧回流。

**715E 左侧 4× 细节通过**　`evidence/715e_draw/detail.py` 用同一 C 布局和生产 svgpreview 渲染 4× 左区，`left-geometry.json` 逐脚证明 IN/GND 不短接。独立 `blind_reply.txt` 判定左半部命名与连通 pass，VCC_5V 支旗未误接 GND，之前小图疑点为分辨率误读。整页、右侧器件、R1 与出画去向仍未验收，生产与布局未改，不端整页通过。

**715F 离线整页三关通过**　`evidence/715f_draw/whole.py` 用同一未改布局渲染 4× 整页，独立 `blind_reply.txt` 确认 5V 输入、3.3V 输出、C1/C2 去耦、R1 本地泄放与全部地回路均可追踪。生产 compile/readability、9/9 脚与三组导体、独立整页视觉分别通过，主审另核 S-22。夹具别名不冒充新实测，原生编辑器、真机和其它拓扑未验收。

**716A 隔离光耦视觉 fail**　`evidence/716a_draw/prepare.py` 补 VCC_5V 后 saved finding 0，GND_PRI/GND_SEC 与 12/12 脚保持。`blind_reply.txt` 指出 PC817 方框圆点缺内部图元，AN excess 140；其 R2.2=AN、副边无正电源两处误读已按网表校正为 R2.2=OPT_OUT、R2.1=VCC_5V，不把误读当拒因。下一批先接有依据的 PC817 原生图元，安规与真机未做。

**716B PC817 原生图元使 B 离线三关通过**　`evidence/700q/native-art/SMD-4-PC817.r0.m0.svg` 的 SHA/primitive/0°未镜像与当前 U1 一致，`evidence/716b_draw/render.py` 用生产 NativeSymbolArt 复用。A 方框 fail，B 的内部 LED、光敏管、光箭头、支路和交叉项通过；AN 无文字经 S-12 复核不是缺陷，主审 S-22 通过。原生历史捕获不冒充当前实测，安规与真机未做。

**717A MCU 密脚视觉 fail**　`evidence/717a_draw/prepare.py` 补 VCC_3V3 并启用 native-attr，saved finding 0，28 已接脚、52 未提及脚，VCC 旗 11、GND 旗 1。`blind_reply.txt` 指出 NC 无显式标记、R2 下拉像电源支路、BOOT0_N excess 350 和 GND 回路未决。`pin-audit.json` 证明隐式 U1.63/U1.64 与未提及脚不混用，但不能代替读图。下一批做 R2/去耦地局部高清和 NC 标记复核，生产未改。

**717B R2/C5 局部 fail 与可视间隙证据**　`evidence/717b_draw/detail.py` 复用同一 LayoutPlan/svgpreview，`clearance.py` 用生产 readability 的 placed body、导体组和零宽穿越尺测得 VCC 竖线距 R2 本体 0.5、R2.2/C5.1 相隔 5。`r2-clearance.json` 同时保存 hard 为空与无电气短接，防止把两种结论混写。下一批复用该局部尺修复可视间隙，长网/NC 另留。

**717C 普通旗标引线的外来本体间距资产**　`drawcompiler.py` 新增 `LEAD_BODY_CLEARANCE`、`_foreign_part_bodies`、`_lead_body_too_close`、`_lateral_flag_path`/`_lateral_flag_lead`，在原阶梯内偏好可视白缝并保持 S-22，不新增布局器。`tests/test_717c_mcu_flag_clearance.py` 钉通用间距、上下向首段和 MCU 全网表；`evidence/717c_draw/main_replay.py` 独立重编、测三段距离并渲染。独立视觉仅签 R2/C5 局部 pass，NC/长网/原生未做。

**717D NC 合同审计与勘误资产**　`evidence/717d_draw/audit.py` 用 CircuitSpec、LayoutPlan fields、readability 和 write_preview 签名实测 `explicit_nc_count=0`、`unmentioned_count=52`。`nc-contract.json` 列全 52 脚并记录 preview/drawapply 缺口；717A–C 的 ERRATUM-717D 统一旧 `nc_count` 含义，旧文件不改。没有显式设计意图不得打叉，后续 shared model/CLI 集成不得绕锁。

**717E 长网标签声明失败矩阵**　`evidence/717e_draw/failure_matrix.py` 复用现有 localLabelObligations，记录 default/reserved-auto/reserved-straight 三次生产编译均在 C5.1 VCC 旗处 0 候选。`declaration-review.json` 保留原始拒因与“非全局无解”边界。下一批复用标签/旗标既有选位做联合通道分析，不再重试 stub 参数。

**717F 标签/旗标联合通道资产**　`drawcompiler.py` 复用 `_lateral_flag_lead` 处理标签带阻挡，新增 `_reserve_local_label_box` 预约 native-attr 属性框，local-label 优先 `_pin_direction` 保持 S-22。`tests/test_717f_boot0_flag_joint_corridor.py` 钉通用预约反例、2 标签/2 同轴短载体、C5 gap 和全网表；`evidence/717f_draw/main_replay.py` 独立重编渲染。最终仅显式声明路径三项视觉 pass，自动长网策略未做。

**717G 自动过弯标签（减负批已退役）**　原 `_route_bend_count`/`_auto_local_label_targets` 与 `compile` 自动派生第二遍已移除；显式 `localLabelObligations`、显式标签载体与通用 `LabelFallback` 保留。`_foreign_pin_lead_walls`/`_lead_hits_pin_wall` 的 pin-wall guard 保留。历史停止证据仍在 `evidence/717g_draw/current-state.json`，不改写旧验收。

**717H 旗标 reach 上限与停止证据**　`tests/test_717h_legal_lateral_row.py` 钉住 `FLAG_LEAD_LIMIT=60` 内标准 S-22 正例、超上限 None 和 pin-wall None；生产恢复停止基线。`evidence/717h_draw/implementation.md` 与 `.tmp_717h_draw/search_summary.log`、`fits_scan.py`、`dogleg_probe2.log`、`search_multileg.py` 记录 ≤60 无解。70 外轴只留 `.tmp` 作被拒证据，不得用于交付。

**717I 局部座位重排资产**　`_local_seat_retry_targets` 从 `flag-body-on-wire` 的旗锚点与同网 lead 找 branch pin，`_try_local_seat_retry` 复用 `_branch_offset_direction`、`_build_one_variant`、`_record_built_candidate` 和 `_time_budget_gate`，只沿行轴逐格外移。`tests/test_717i_local_seat_retry.py` 钉通用 target/反例、首次接受即停、墙钟调用和自动/显式 MCU 全网表；`evidence/717i_draw/main_replay.py` 与 `explicit_replay.py` 独立双入口重编。不是手写 LayoutPlan，也不是参考模板。

**717J 机制研究资产**　`evidence/717j_draw/reverse-mechanisms.md` 记录竞品关系推导、首次适配/登记与局部回退的证据及 unknown；`boardwise-mechanisms.md` 记录 `_variants`/`_build_candidate`/readability/rank 与预约耦合点。`MECHANISM-MAP.md` 限定只作 `_Placement`/`_Variant` 来源，`NEXT-EXPERIMENT.md` 预注册非 MCU R/C 四输入和真实文字/预约/变异判伪。不得搬第三方对象模型或用图片相似度验收。

**717K 计划与修订探针资产**　`tasks/717k_rc_mechanism_plan.md` 把原预注册改成三个独立比较组，并明确证据优先、缺口才改。`evidence/717k_draw/planning_probe.py` 只复用生产 compile 检查文法与声明可行性；最终宿主拓扑以 J1 为三脚核心、HOST_OUT 为单脚标签见证，OUT 保持 R1.2/R2.1/C1.1 三成员。统一 `serviceLayout.pinGap=30` 后复用 `_native_label_visibility` 的 separate-runs 分支，T3/T2a/T2b 各有 3 个 OUT `native` 标签且无 `native-hidden`。这不是正式逐脚、视觉或原生验收；后续优先复用现有预约与分载体可见机制，不另建布局器。

**717K-K1 冻结输入与证据尺资产**　`evidence/717k_draw/inputs/` 真实保存 3 份 CircuitSpec、5 份 PresentationSpec、合成离线 profile 与文件/规范化摘要 manifest。`k1_replay.py` 只复用生产 compile/readability/derive_netlist 和几何尺；五臂全部候选 saved/independent hard/grammar 为空、11 脚一致、collisionPairs 为空。`tests/test_717k_rc_mechanism_experiment.py` 含三类网表负控与人工重叠负控；主代理 focused **9 passed**，脚账/碰撞变异各 **1 failed, 8 passed**，恢复后各 **1 passed** 且 SHA 一致。原生文字锚未校准、pin-channel 只是合成脚点足迹；K2–K5、视觉、原生与全量未做。见 [K1 主验收](verification/717k_draw/K1-MAIN-REVIEW.md)。

**717K-K2 预约轨迹与交付 stub 对账资产**　`evidence/717k_draw/k2_replay.py` 以进程内窄 spy 绑定 `_Built.plan` 接受候选，记录 `_pre_group_label_lanes`、`local_first`、`_take_lane` 和交付侧 `_label_stub_candidates`。T1 先序预约来自 pre-group；隔离后 `local_first` 独立生效。普通 HOST_OUT 没有 local carrier plan 或 LayoutSegment，验收只用 anchor/方向及 delivery 格 ⊆ 预约格，原生导体未验。主代理 focused **15 passed**，开关/local_first 两类生产变异先红、恢复分别 **5/4 passed** 且 SHA 一致。T0/T1 几何对象相同，hash 仅随来源/provenance 改变；K3–K5、视觉、原生与全量未做。见 [K2 主验收](verification/717k_draw/K2-MAIN-REVIEW.md)。

**717K-K3 文字包络与双尺对照资产**　`evidence/717k_draw/k3_replay.py` 对 T2a/T2b 全部 fresh 候选逐一读取 OUT LayoutLabel，现场复算 `text_width`、`font_text_box` 与 `textmetrics.render_width`。共 18 个标签盒均为 21/48，与生产盒同尺并覆盖约 9.5216/47.1791 的 Arial 参照；11 脚、独立 hard/grammar 和碰撞账保持。主代理 focused **21 passed**；字符计宽/固定盒宽两类生产变异先红，恢复分别 **6/7 passed** 且 SHA 一致。结论仅限 LayoutPlan 层，中文宿主墨迹、K4–K5、视觉、原生与全量未做。见 [K3 主验收](verification/717k_draw/K3-MAIN-REVIEW.md)。

**717K-K4 分载体可见性与预约资产**　`evidence/717k_draw/k4_replay.py` 用生产 `derive_netlist.segment_conductors` 分组、`_on_polyline` 绑回 label anchor，并按 `_Built.plan` 对象身份记录 `_reserve_local_label_box` 和 `_native_label_visibility`。T0 一条连续 OUT 导线无标签，T3 三条单脚组件各一个 `native` 名字；9/9 标签同构建 `far==anchor` 且格非空，试框与最终盒不同均披露。主代理 focused **28 passed**，separate-runs/预约格两类生产变异先红、恢复均 **7 passed** 且 SHA 一致。结论只到 LayoutPlan/text_mode，K5、视觉、原生与全量未做。见 [K4 主验收](verification/717k_draw/K4-MAIN-REVIEW.md)。

**717K-K5 P44、回退审计与视觉判废资产**　`evidence/717k_draw/k5_replay.py` 证明局部座位/表达回退均 not-triggered，13 个候选 P44 全部独立重算，P2/P3/P4 负控有效，主 focused **33 passed**。五臂诊断渲染在 `renders/`，独立 `blind-visual.md` 判全部 FAIL：HOST_OUT 脱线、GND 混向、R2/C1 地端不齐，T0/T1 另有 S-22 与无 OUT 名，T2a/T2b 小蓝标不可辨。`ERRATUM-K5-TOPOLOGY.md` 纠正 R1/C2 并联的旧错误：R1 串联、C2 输入旁路、R2/C1 输出并联。机器绿不得覆盖视觉判废，下一批只侦察 HOST_OUT 离线可见载体，不另起布局器。见 [K5 主审](verification/717k_draw/K5-MAIN-REVIEW.md)。

**717K-K6A HOST_OUT 交付短桩与预览缺口资产**　`k6-t0-module-plan.log` 证明 T0 的真实 `module_plan` 已生成 HOST_OUT `(355,715)→(365,715)` 短桩，downgrade 明确 host 无法放 netlabel，必须由该线载名。`svgpreview._label_carrier_row` 只读 LayoutPlan segments，调用端在无 carrier 时画静态 bbox，故预览脱线。推荐 `render_svg` 可选消费真实 `PlanDrawWire`，默认空保持旧字节；不改 LayoutPlan 或另选 stub。`k6-t3-module-plan.log` 另证 OUT 两处 native-off-carrier 拒绝，须另批，不与 HOST_OUT 预览修复混同。见 [K6A 侦察](verification/717k_draw/K6-HOST-OUT-RECON.md)。

**717K-K6B 交付线预览与单项视觉资产**　`render_svg` 新增可选 `delivery_wires`，消费真实 PlanDrawWire、按 net+points 去重并复用 `wire_name_row`/`_stub_name_row`，缺省输出不变。T0/T1 的 10 条交付线仅新增 HOST_OUT 一条，短桩和名字已显示，LayoutPlan 未改。主 focused **126 passed**；丢线/name-row 两类生产变异先红、恢复分别 **6/7 passed** 且 SHA 一致。`renders/k6/details/` 的局部矢量图由独立 `k6-blind-visual.md` 签 HOST_OUT 单项 PASS，仅关闭该项；T3 native-off-carrier 与 K5 其它拒因未关闭。见 [K6B 主审](verification/717k_draw/K6B-MAIN-REVIEW.md)。

**068P 反激原分岛首编**　当普通排法的导线穿过误差放大器，独立整页仍有候选预算且没有额外挂接或锁定等声明时，编译器可在同一主岛内把反馈组试排到整流器上方。分压中点的第三脚只参与放件估算，最终仍按原分岛布线、装页和检查。输出取样与回流均走连续实线。光耦至补偿电容仍跨岛同名连接，不能算作连续实线。回归见 `tests/test_068p_flyback_retry.py`。

**068D4 同岛补偿摆位**　光耦和补偿件已在同一反馈行时，若两者以唯一双脚信号相连，且该行只有一个额外原边回流件、未被其他角色占用、另一端是全电路单脚信号，重试可利用其回流端估算摆位。显式路径优先，锁、挂接和方向保护仍有效。临时提示只传给反馈行的放件估算，最终布线只用用户路径。原题单独的补偿岛不会移动。回归沿用 `tests/test_068p_flyback_retry.py`。

**068U 异网引线交叉复核**　沿用现有布线器，按整网脚表排除同网引线。原四岛反激和三岛对照分别记录候选代价、引线内部交点及器件端接触。交点没有接点也要单列读图风险。复核见 `evidence/068u_draw/REPORT.md`，路由回归沿用 `tests/test_068p_flyback_retry.py`。

**068N 固定输出稳压器**　原库 AMS1117-3.3 的 SOT-223 符号把 1 脚标作 `ADJ(GND)`。LDO 语法在固定型号、脚表和已声明的地网一致时局部识别该脚，保持原符号不变。2、4 脚同为输出，分接两网仍拒绝。在双脚避让的重试中，优先选择输出支路的回流脚位于核心下方的姿态。回归见 `tests/test_068n_fixed_ldo.py`。

**068M 默认双脚避让**　原搜索完全失败时，若双脚器件的位号和值分别遮住自身一个脚尖并阻塞旗位，编译器可以在剩余预算内复用原摆位，局部重排两行。只接收零硬错误、零容忍的候选。离线计划把移动的属性写到对应文字框的左下角。单脚遮挡、显式文字侧及已有可用候选沿用原规则。回归见 `tests/test_068m_default_rows.py`。

沿用 `draw compile`、`draw plan --keep-names` 和逐脚回验。[068D 任务书](../tasks/draw_lightweight_068.md) 把无手调首图、声明简化和局部修改分开记录。用 `mainPaths` 表达必要关系，用 `partTexts` 和 `textPlacement` 指定文字侧向，检查计划中的 `attributeMoves`。逐项比较器件、脚尖、导线顶点和文字框，来源摘要随输入改变。离线计划不能证明宿主已保存或原生图面已通过盲读。

分岛图在 `textPlacement` 取 `native-attr` 时，用 `readability._flag_body_offence` 检查旗标自身的直引线和折引线。此模式可能改变旗位和页面打包。要单测文字移动，先用同模式且无 `partTexts` 的图作对照，再加如 `"partTexts": {"T1": "above"}` 的声明。`islandlayout` 复用 `_line_boxes` 和 `host_row_box` 测量该侧的位号和型号，找不到合法位置时报出位号和侧向。用 `tests/test_068d_native_flags.py` 与 `tests/test_068d_native_rows.py` 回归。

**068L 行间下拉候选**　`tests/test_068l_interrow.py` 检查单核心下拉信号的第二走法、回地接点、逐脚分区和候选预算。首选沿用原排序，行间走法只在有余量时试排。离线预览与原生图面分开验收。

**068J 局部读图**　`tests/test_068j_preview.py` 检查密脚行、旗名、地符号和零宽或零高本体。虚线轮廓只标出几何缺口，不能代替实测本体。`tests/test_068j_local_reading.py` 检查下拉回地通道两侧的间隙、旗线折点，以及同组电容的位号和数值归属。重排后按预览框和宿主字行分别核对，保留锁、显式布局和既有缺旗提示。仅离线验证，原生图面未验收。

**068I 信号下拉**　用 `tests/test_068i_signal_shunt.py` 检查普通 `ic-periphery` 单核心图的两脚信号。直连时保留原位。若信号绕过一排电源旗，可在原页锚下尝试将下拉件的地脚对齐核心同侧地脚。需复核整图、未涉及的信号、锁和侧向声明，试排不合格时保留已通过检查的图。合成题 `BOOT0_N` 连接 U1.12，库中该脚名为 `PA0`，`PB8-BOOT0` 是 U1.61。保留原网表以复测几何，实际选脚需另行确认。离线副本的电源旗缺少目标网实测。

**068H 整页单核心**　若模块只重复列出整页器件，可省略 `modules`。共地光耦用 `{"grammarRef":"mixed-island","textPlacement":"native-attr","labelPolicy":{"highFanout":"wire"}}`，MCU 用 `{"grammarRef":"ic-periphery","textPlacement":"native-attr"}`。仍要保留有实际分组、归属或锁定含义的声明。光耦的唯一上拉能就位时，现有放件器还会尝试将一端接单脚信号、另一端直连核心左侧脚的自由串阻放到同一行。显式自由件、输入方向冲突或位置不合法时保留原排位。用 `tests/test_068h_inline_input.py` 检查上拉、输入直线与保留条件。

**068G 单岛上拉与同网补脚**　`mixed-island` 单模块、单核心、无锁，开启 `native-attr` 和 `highFanout=wire`，电源朝上且地朝下时，编译器会尝试把一只带可解析阻值的自由上拉件放在核心信号脚和最近的对地支路之间。要求电源网仅此一脚，高扇出信号的其他成员均能明确归属，姿态、格点和空间允许。默认扇出保留原位。路由阻挡表与线路目标共用 `_sibling_members`，显式 NC 和同坐标异网对象仍然阻挡。复测见 `tests/test_068g_pullup_seat.py` 和 `tests/test_068g_sibling_wall.py`。本地 `evidence/068g/` 将原库与离线继承同族几何的副本分开，后者不算目标网实测。不得用副本证明真机可交图。

**068F 供电与单脚标签**　先核对电源网的声明。`VBAT` 和其他 `VIN` 引脚不再互相自动补入同一网络，显式同网与 NC 仍按声明处理。`native-attr` 模式下，整页只有一个成员的网优先选从锚点到文字框中心无遮挡的合法位置。跨模块网在局部只剩一个脚时，保留原有标签位置规则。如果全部受阻，仍用第一个合法位置。这个偏好不能保证文字总是离所属引脚最近，须看图复核。岛内多脚信号若需连续实线，可显式声明 `"labelPolicy": {"highFanout": "wire"}`，逐网检查导体，另查交叉。电源仍须使用已核验的旗标。回归见 `tests/test_068f_backup_pin.py` 和 `tests/test_068f_label_owner.py`。

**068E 单岛文字**　遇到地旗引线无处可放时，先在器件实际姿态下核对位号、数值框与自身脚尖。默认模式保留符号锚点。若允许原生属性移动，在展示声明中加入 `"textPlacement": "native-attr"`。普通器件的声明文字框严格包住自身脚尖时，可由现有排字逻辑选择侧边，省去逐件 `partTexts`。检查 `attributeMoves` 是否指向移动后文字框的左下角（wire `net` 可见标签 `Name` 写预留行框左下角并显式 `alignMode=LEFT_BOTTOM(3)`，与器件行左下角约定一致；隐藏标签 v2 只写 `valueVisible=false`），原地文字不应增加写入。器件身份不全时保留计划拒绝，另外核实同名连接和实线连续性。回归见 `tests/test_068e_single_island.py` 和 `tests/test_068e_attribute_moves.py`。

## 0. 开发前必读与记账规则

1. 通用纪律读根 [`AGENTS.md`](../AGENTS.md) 与 `boardwise` skill；绘制裁决读`boardwise-draw` skill；长期流程与全生命周期路线总纲读 [`docs/draw-development-process.md`](./draw-development-process.md)。任务派单入口仍是 [`tasks/draw-line.md`](../tasks/draw-line.md)。
2. **先查本文的资产表，再写派单。** 派单必须写明：复用哪个现有资产、它为什么不够、只补哪一层薄缺口。禁止绕开资产盘点另起第三套模型、布局器、网表语义或真机执行器。
3. 所有 agent 局部调整记 **`agent-adjusted`**；编译器生成记 `automatic`，历史重放记`reference-replay`。三者不得混账。`route` 只说明来源，不证明图好。
4. 本文所列“已有”指**仓库中存在代码/合同/测试或证据**，不等于当前混合工作树已经验收，也不等于已发布。具体批次仍需核当前 SHA、测试和适用边界。
5. 新旧事实冲突时：**CircuitSpec 的电气事实、宿主回读、实际 pin 几何优先**；几何 hash 只证明“没动”，不证明“能看”。没有新的独立视觉，不得把旧判废图当基准。

## 1. 资产总图：已有的 agent 主链与辅助链

```text
电气事实 / 宿主回读
  ↓
draw explain、v4-facts、doc.list、geometry、component_pins、netlist、render
  ↓
AI：判断功能组、必须共岛的拓扑、拆/接/局部移动及停止条件
  ↓
draw move-propose（语义理由 → v1 工作单；`--layout` 从离线 LayoutPlan 写 v2 工作单）
  ↓
edit plan --move（工作单一致性检查 → ChangePlan；`--layout` 离线规划同一 planner，写 plan+after）
  ↓
moveblock：目标空闲、导线重画、逐脚后置条件、netlist identity
  ↓
edit preview / edit apply（经授权才写）
  ↓
sch.netlist + draw lint + export.render + 独立逐岛视觉
```

**整图初稿与局部移动两条链（2026-12-27 轻量化裁决更新）**：上文 `move-propose → edit plan --move` 链适用于**已有页局部移动**（live `move-block` 的 `edit preview`/`edit apply` 的 `--file` 可省，见 `cli.py` `_cmd_edit_preview` 分支）。**全新整页初稿主链**走轻量 `agent-adjusted` 规划落图：实测 `--profiles` 与脚号 → Agent 提紧凑座位 `proposal.json`（只含 `parts` 座位/朝向与网策略；去耦贴供电脚、同组靠拢）→ `boardwise draw plan --agent-proposal <proposal.json> --circuit <c.json> --presentation <p.json> --profiles <pr.json> [--page <活页uuid> | --page-box 0,0,1170,825] -o <plan.json> --out-layout <layout.json> --json <sum.json>`（live 绑 `--page` 时**不要传其它页的 `--preflight`**，页幅/keepout 由活页自读；产出为 `agent_direct_plan` 1:1 直译的 `draw-module`，标签载线与旗 `Name` 水平移动走 `attributeMoves`，不回退 `module_plan`）→ 授权后 `boardwise draw apply` 落图（**`edit preview`/`edit apply` 不收 `draw-module`，会 exit 5 并提示走 `draw apply`**）→ 宿主保存关工程从磁盘重载 → Protel2/网表逐脚核对 + 原生 PNG 亲看。`draw compile` 降为可选草稿器，规划/编译链做删减减重。

## 2. agent 可直接复用的工作单与局部操作资产

| 资产 | 已有实现与证据 | 能做什么 | 边界与当前缺口 |
|---|---|---|---|
| **DSH 绘制入口与同会话闸** | [`dsh-plugin/src/draw-tools.ts`](../dsh-plugin/src/draw-tools.ts)、[`draw-tools.spec.ts`](../dsh-plugin/tests/draw-tools.spec.ts)、[`register.spec.ts`](../dsh-plugin/tests/register.spec.ts) | `boardwise_draw_workflow`（追加在工具顺序末尾）返回必读文件、绘制工具顺序、P7 图面检查和标准回执；同一 Session 未先调用入口时，由 `tools.guard` 单调拒绝且只拦 `boardwise_draw_compile` / `boardwise_draw_plan` / `boardwise_draw_lint` / `boardwise_draw_v4_facts` / `boardwise_draw_explain`，不新增 `tools/pre-execute` listener，其它工具直接放行 | 只证明本 Session 调过入口，不证明文档已读懂，也不约束阶段顺序或证明已落图；文档阅读依赖 skill 与工具返回清单，闸态按插件实例与 Session 对象隔离。DSH 绘制面没有原理图 apply 工具，离线 plan 不得写成原生落图 |
| **`.eprj3` 离线页后处理与 Gate 1 自审（`eprj3gen`）** | [`eprj3gen.py`](../src/boardwise/engines/eprj3gen.py)、[`test_eprj3gen.py`](../tests/test_eprj3gen.py)、[API](verification/d1-eprj3-gen/API.md)、[验收报告](verification/d1-eprj3-gen/REPORT.md)、[CLI 合同](verification/d1-eprj3-cli/CONTRACT.md)、[CLI 测试](../tests/test_draw_eprj3_cli.py)、[`contracts/module-owners.json`](../contracts/module-owners.json) | 纯函数离线后处理与 Gate 1 自审：`sync_flag_name_attr` 将旗 `Name` ATTR 写成 5 网格显式绝对坐标（GND `(fx, fy-25)` `CENTER_MIDDLE`、Power `(fx, fy+15)` `CENTER_BOTTOM`，非零旋转/镜像/未知类具名跳过）；`audit_grid5` 只报 `off-grid-5`，`snap_to_grid5` 才落改动且不改 `parentId`；`ensure_flag_library_blocks` 按调用方真实库文档补 `SYMBOL`/`DEVICE` 前缀块并报 `missing-library-block`/`library-block-conflict`；`plan_label_placement` 用 `conservative_text_box`（`textmetrics.render_width`）在有限 5 网格候选阶梯做贴线端标签避障，全阻报 `label-unplaceable`；`audit_esch2_page` 输出 `boardwise.eprj3Gate1Audit/1`（图幅/标题栏禁地、5 网格、旗名、文字框碰撞、逐脚并查集与期望网表） | 仅离线页级后处理与 Gate 1；不是布局器、不替代 `draw compile`，不替代官方 `format validate`（`REF_UNVERIFIABLE` info 边界见 API）、不替代 Gate 2 宿主 Protel2 逐脚回读或 Gate 3 原生 PNG 视觉；已接正式离线 CLI `boardwise draw eprj3`（`cli.py`/`commands/draw.py` 薄壳转调模块函数，handler 不另造算法或序列化）：`audit-page`（`audit_esch2_page`，`--expected-nets`/`--expected-nc`/`--sheet-attrs`/`--json`）、`sync-flags`（`sync_flag_name_attr`，必填 `--out` 拒绝原地覆盖）、`grid-audit`（`audit_grid5` 只读）、`snap-grid`（`snap_to_grid5`，必填 `--out` 不改 `parentId`）；`--json` 放子命令后写报告（父 `draw` 无 `--json`），退出码沿用 `draw lint` 尺 `0/1/2`；`ensure_flag_library_blocks`/`plan_label_placement` 暂未提供命令行子命令（留后续独立批）；无工程容器入库 |
| **声明式离线整图生成入口 `draw pages-gen`（第一阶段复用底座）** | `src/boardwise/engines/extpages.py`、`src/boardwise/cli.py`、`tests/test_extpages_reuse.py` | 读声明式 TOML/JSON（`[schematic] layout = "pages"`），经外部 `easyedatool`（`--exe`/`BOARDWISE_EASYEDA_TOOL_EXE`）离线 `gen` 到干净目录工程，私有库 `out/lib` 隔离；默认离线拒绝缺 `lcsc` 联网（`--allow-online-lcsc` 才按 `^C\d+$` 限速 `lib pull --no-3d`）；`--expect` 逐脚对拍冻结网表并逐页 `render` PNG | 外部底座不分发、不进发布包；独立新整图入口，不替代局部修图链（`edit`/`move-propose`），旧编译器保持冻结；报告恒标 `hostNativeChecked=false`，宿主 Protel2 与原生渲染三关另行核对 |
| **`draw preflight` + `--preflight` 图幅证据** | [`cli.py`](../src/boardwise/cli.py)、[`commands/draw.py`](../src/boardwise/commands/draw.py)、[`test_700ai_draw_preflight.py`](../tests/test_700ai_draw_preflight.py)、[`test_700aj_page_size_chain.py`](../tests/test_700aj_page_size_chain.py) | 只读确认项目/页身份、真实 Width/Height、项目位号池与写授权；compile/plan 消费同一份版本化报告，live plan 在 compile/build 前重读图幅和页身份，apply 再核图幅与标题栏，A3↔A4、异页证据、unreadable 与手工声明冲突均拒绝 | 纯离线显式 `--page-box` 只是诊断，不是 live 证明；apply 不再接受手工 box 替代 unreadable 真实页。页编译器只消费默认 box-derived 标题栏，非默认角/inset 目前具名拒绝；未新增 DSH 工具，真机由当批评审单独记账 |
| **`draw move-propose`** | [`engines/agentadjusted.py`](../src/boardwise/engines/agentadjusted.py)、[`cli.py`](../src/boardwise/cli.py)、[`commands/draw.py`](../src/boardwise/commands/draw.py)、[`test_agentadjusted.py`](../tests/test_agentadjusted.py) | 从 V4 evidence、designators、grid delta 和语义理由生成 `boardwise.agent-adjusted-move/1` 工作单；`nextCommand` 指向既有 `edit plan --move`；可选 `toRotation` 只声明单未镜像器件的 LayoutPlan/file 角旋转，目标空闲与网表一致仍标为未证明。`--layout` 离线分支从已编译 `boardwise-layout-plan` 写 **v2** 工作单：`evidenceSchema=boardwise-layout-plan`（真实值，不写 V4）、`sourceKind=offline-layout`、五个输入 hash、`identity` 全 `null`、`coverage.complete=false` 列三处缺口 | **不是布局器，也不执行写入。** `recompile-with-locks` 只适用于 direct move 被附件拒绝后的特定场景，且要求整 module 成员、合法旋转、非镜像；不能拿它解决任意拆/接或镜像问题 |
| **`edit plan --move --work-order`** | [`test_591_work_order.py`](../tests/test_591_work_order.py)、[`docs/draw.md`](./draw.md) §「The work order becomes a ChangePlan input」 | 在打开 bridge 前核工作单 schema、`mode=agent-adjusted`、`status=proposed`、器件组与 delta；生成带 `route="agent-adjusted"` 的 ChangePlan。`--layout` 离线分支在 `_open_cli` 前核五个 hash 与 v2 来源，用**同一** `plan_wires`/`check_target_free`/`plan_islands` 规划并写 `<stem>.after.json`；产出的计划 `source.mode=offline-layout`、`source.idKind=layout-index`，**`edit apply` 按三个独立锚拒绝（可读不可执行）**；`move`/`wireOp`/附件行的结构化 id 以 `layout:part:`/`layout:seg:`/`layout:label:`/`layout:flag:` 开头时同样在 `_open_cli` 前拒绝，全删三来源键不可绕过，只查结构化 id 字段不扫理由/值文本 | 工作单只是声明一致性检查，**不是质量证明**。仍需 moveblock 和 live guards；离线计划永不等于宿主可执行 |
| **P2a 已编译布局移动** | [全页脚位](../tasks/p2_page_pins.md)、[回归](../tests/test_p2_page_pins.py) | `plan_layout_move` 按 profile 核对全页脚位；附件规划与布线重算共用同一张表，`after.pinTips` 仍仅移动组 | 只生成离线计划。缺脚拒绝；未声明的直挂标签和跨界 T 仍拒绝，不能自动挪动占位器件 |
| **P2b/c 离线附件与固定 T** | [工作单约束](../tasks/p2_local_edit.md)、[直挂标签](../src/boardwise/engines/directlabels.py)、[固定 T](../src/boardwise/engines/fixedjunctions.py) | v2 `directLabelDecisions` 指定唯一脚尖标签随动或留置；`keepJunctions` 与显式 `wirePaths` 配对，重新证明原点上同网的一动一静两条线仍构成相同 T。计划绑定摘要，投影时重新推导，仍跑原有全页检查 | 留置仅直线接回原锚点，保留文字盒；[可见直挂字被异网线穿过则拒绝](../tests/test_p2_direct_print.py)。不迁移跨界 T，不接受重叠、额外交点、删折点或网名猜测。占用备选是逐张显式工作单，不是自动寻位 |
| **P2d 原始页读回** | [读回与回退](../tasks/p2_page_replay.md)、[适配](../src/boardwise/engines/pageimport.py)、[合成回归](../tests/test_p2_page_import.py) | `import_page` 返回 `reference-replay` 布局、符号表、图幅、来源清单及绑定摘要的 `.circuit` 草稿与 `.presentation`。`verify_page_import` 重读原件核对实例、单元、脚尖、线组、文字盒和附件，回退不覆盖源页；`render_import_preview` 只在诊断副本过滤隐藏字 | 归档页 UUID 不是宿主目标。`strict=True` 拒绝含未支持项的页，逐项见 `sidecar.unsupported`。读回相同不等于整页可读、宿主校准或计划可执行 |
| **P2e 锁的坐标系** | [锁合同](../tasks/p2_lock_frames.md)、[转换](../src/boardwise/engines/lockframes.py)、[回归](../tests/test_p2_lock_frames.py) | `module` 局部点加 frame 原点得到页点，含旋转；`page` 直接使用页点，只锁位置。先在同一页编译器验证同位，再测冲突 | 不将页锁解释成岛内锁；不能据此推断单模块入口接受 page 锁 |
| **离线 `isolate_part` / `attach_part` 数据 API** | [`engines/islandedit.py`](../src/boardwise/engines/islandedit.py)、[`test_islandedit.py`](../tests/test_islandedit.py)、[`evidence/islandedit/SUMMARY.md`](verification/islandedit/SUMMARY.md) | agent 已决定目标后，把器件从非 core 源岛隔离为新功能岛或接回同组目标岛；清理过期 attachment，保留 module.parts，复用结构与 archipelago 校验 | **只有引擎 API，没有 CLI/自动布局/画布写入。** 必须处理 core、owner 依赖、重复件、跨 group 和 seriesBranches 拒绝；传 `circuit=` 才运行完整网表关系校验，未传只有结构半段 |
| **`moveblock` 整块移动** | [`engines/moveblock.py`](../src/boardwise/engines/moveblock.py)、[`test_037_moveblock.py`](../tests/test_037_moveblock.py) | 组解析、grid 检查、目标空闲、内部线平移、边界线正交重画、`postcondition_problems`、逐脚网表身份；v2 另支持单未镜像普通器件旋转 | 宿主不会替移动件拖动旧导线，所以必须重画。带 label/netflag 附件的边界线会拒绝；跨 pin T、未知/重复位号、off-grid 也会拒绝。**没有通用的 isolate/attach 语义操作** |
| **700V–700V3A 单器件旋转（moveVersion 2）** | [`core/changeplan.py`](../src/boardwise/core/changeplan.py)、[`engines/moveblock.py`](../src/boardwise/engines/moveblock.py)、[`engines/agentadjusted.py`](../src/boardwise/engines/agentadjusted.py)、[`cli.py`](../src/boardwise/cli.py)、[`test_700v_repose.py`](../tests/test_700v_repose.py)、[`test_700v2_repose_after.py`](../tests/test_700v2_repose_after.py)、[`test_700v3_repose_live.py`](../tests/test_700v3_repose_live.py)、[`test_700v3a_sibling_routes.py`](../tests/test_700v3a_sibling_routes.py)、[`700V2 验收`](verification/700v2/MAIN-REVIEW.md)、[`700V3A 验收`](verification/700v3a/MAIN-REVIEW.md) | 工作单可选 `toRotation`；v2 显式 `moveVersion: 2 + to.rotation`（LayoutPlan/file 角），支持单件 0/90/180/270 旋转及可选平移。旋转后的 pin/body/text、目标占位、after-proof、fake live 写回均有证据，live 边界经 `editor_pose()` 做 raw↔LayoutPlan/file 转换；新脚尖与兄弟路径会避让并在返回前检查 T/180° | **只限单个未镜像普通器件，且附件只允许 keep。** 镜像、多器件、CBB/netflag repose、直接脚附件、受影响线 junction 具名拒绝；无附件 v2 也必须有 proof。只有离线/fake 证据，真机、P5、native 和视觉未覆盖 |
| **`move-block attachmentOps` 数据合同** | [`core/changeplan.py`](../src/boardwise/core/changeplan.py)、[`test_700r_attachment_move_contract.py`](../tests/test_700r_attachment_move_contract.py)、[`700R 任务书`](../tasks/700r_attachment_move_contract.md) | 用版本化行陈述 netlabel/netflag 的 `keep` / `move-with-group`、所属 wireOps、原/目标位置与姿态；reader/builder 同责校验，旧计划缺省字节不变 | **合同本身不是移动能力。** 700S1/S2 已补离线规划与 after，700T 已接执行；无有效 after-proof 时 apply 仍零写拒绝 |
| **700S1 附件清单与受守卫导线规划** | [`engines/moveblock.py`](../src/boardwise/engines/moveblock.py)、[`test_700s_attachment_move_plan.py`](../tests/test_700s_attachment_move_plan.py)、[`700S1 任务书`](../tasks/700s_attachment_move_plan.md) | `plan_attachments` 从合成 sch.geometry 生成附件行；`keep` 保留固定远端，`move-with-group` 平移一脚一直 stub 一末端附件；`plan_wires` 重算期望行，手造 ops 不能绕过其它脚/T/覆盖检查 | **只有两种简单形状的离线规划。** 700S2 已有 after；page_pins 空表也算未覆盖，700T 的执行仍需 after-proof 与 live 回读 |
| **700S2 LayoutPlan after 与完整离线检查** | [`engines/moveblock.py`](../src/boardwise/engines/moveblock.py)、[`engines/readability.py`](../src/boardwise/engines/readability.py)、[`test_700s2_move_after.py`](../tests/test_700s2_move_after.py)、[`test_700s2_collinear.py`](../tests/test_700s2_collinear.py) | `layout_after_move` 按显式 id→索引映射投影器件、导线、附件和所属文字；`review_move_after` 比较全页派生网表/wired 状态并跑 readability 与显式 `collinear_wire_overlaps`；受影响线附件必须全覆盖 | **只有离线 after，不是视觉通过或执行能力。** 旧 check 不自动增加 180° 规则；无法由 after wireOps 唯一重证的受影响线 junction、无 wire 直接脚附件仍拒绝，700T 才接 apply |
| **700T 工作单、after-proof 与受守卫执行** | [`engines/agentadjusted.py`](../src/boardwise/engines/agentadjusted.py)、[`engines/moveblock.py`](../src/boardwise/engines/moveblock.py)、[`cli.py`](../src/boardwise/cli.py)、[`test_700t_after_proof.py`](../tests/test_700t_after_proof.py)、[`test_700t_attachment_apply.py`](../tests/test_700t_attachment_apply.py)、[`test_700t_v4_wire_attr.py`](../tests/test_700t_v4_wire_attr.py)、[`test_700t_netflag_replacement.py`](../tests/test_700t_netflag_replacement.py) | 工作单携带附件决定与 after-input；live planner 生成附件行和 `plan.after.json`，apply 重算 proof 后按 parts→删线→附件→重画→回读执行；支持 netflag delete+place_power、V4 wire-attr 换 id 和边界线 `wireRoutes: straight` | **仅限已验证形状。** 无 wire 直接脚附件、无法唯一重证的受影响线既有 junction 和 wire-attr move-with-group 仍拒绝；replacement 必须同 net/to/rotation/glyph 且唯一，额外增删不通过，P5 未验收 |
| **700AF 共享直出干线与显式结点** | [`engines/moveblock.py`](../src/boardwise/engines/moveblock.py)、[`test_700af_shared_wire_junctions.py`](../tests/test_700af_shared_wire_junctions.py)、[`P5 离线结果`](verification/700af/p5/result.json)、[`700AF 主审`](verification/700af/MAIN-REVIEW.md) | 显式 `wirePaths` 的分支起点可落在唯一同网 sibling 内部顶点，after 派生 `LayoutJunction`；或终点接唯一未受影响同网既有端点。每根最多改一个锚，依赖有根无环，异网/歧义/双端改锚/共线重叠仍拒；不改 ChangePlan 或 after-input schema | 本行只覆盖 v2 + attachment path + 显式点列；v1 由 700AL 扩展。不允许重复共享段，不给自动 router/wireRoutes 新自由度；共享干线 live/apply/native 未验收；700AL 另证 fake apply，P5 诊断视觉与机器读数分开记账 |
| **700AL 多器件平移与既有 T 唯一迁移** | [`engines/moveblock.py`](../src/boardwise/engines/moveblock.py)、[`engines/agentadjusted.py`](../src/boardwise/engines/agentadjusted.py)、[`test_700al_group_shared_t.py`](../tests/test_700al_group_shared_t.py)、[`after 预览`](verification/700al/after.png)、[`主审`](verification/700al/MAIN-REVIEW.md) | v1 多器件同一 delta 也可声明 wirePaths；before T 只在 after wireOps 以同非空 net、同参与 wire IDs 唯一重证时迁移，未受影响 T 保留、旧 T 替换、新 T 去重。复合链覆盖两移动件、内部线、两个 keep 标签、电源旗、共享 T、NC 和全部文字，fake apply 保存一次，NC 误接不保存 | **只证明该显式复合形状。** 跨未受影响线、异网、歧义、参与集变化、mid-run 和无 after T 仍拒绝；不支持任意 T、自动干线、多人旋转或真机。after.svg/png 是诊断预览，不冒充 native/视觉验收 |
| **700AG 目标姿态文字与 measured pin rows** | [`engines/agentadjusted.py`](../src/boardwise/engines/agentadjusted.py)、[`engines/moveblock.py`](../src/boardwise/engines/moveblock.py)、[`engines/svgpreview.py`](../src/boardwise/engines/svgpreview.py)、[`test_700ag_measured_text_after.py`](../tests/test_700ag_measured_text_after.py)、[`校准证据`](verification/700ag/calibration.json)、[`700AG 主审`](verification/700ag/MAIN-REVIEW.md) | v2 after-proof 用目标 pose 的 `symbol_rows` 只补 before 缺失的 reference/value kind；preview/readability 共用 `pin_rows`，measured number 替代通用脚号，name-only 不删通用 number；无校准 profile 保持旧 SVG 字节 | **只消费已有测量，不推广到其它姿态。** 直接 layout_after_move 缺省不变，非 v2/缺测量不补字；校准来自既有 native SVG，不是新真机测量。P5 的 U5 基线文字冲突未清，native/live/apply/最终视觉另账 |
| **700AH U5 功能岛平移** | [`engines/moveblock.py`](../src/boardwise/engines/moveblock.py)、[`engines/agentadjusted.py`](../src/boardwise/engines/agentadjusted.py)、[`离线结果`](verification/700ah/result.json)、[`U5 放大图`](verification/700ah/after-u5-zoom.png)、[`700AH 主审`](verification/700ah/MAIN-REVIEW.md) | 复用 v1 整块移动与附件合同：U5 `(50,15)`，LED_K/PGND/COMP 以 move-with-group 平移合法直桩，LED_A 以 keep 保留原标签并用 `wireRoutes: straight` 直连；after-proof 与 32+2NC 全通 | **仅限这个已测形状与离线证据。** bent stub 不得 move-with-group；不改生产算法、不碰 U4/SEC_GND、不称 native/live/apply/最终视觉通过 |
| **`avoid_from_geometry` 局部布线障碍场切边** | [`engines/addcomponent.py`](../src/boardwise/engines/addcomponent.py)、[lw3 实测](verification/draw-lightweight-overnight/lw3/REPORT.md) | 从 `sch.geometry` 快照按网切出 `ObstacleField`（`edges`/`own_edges` 与顶点）：扁平 `Line` 偶数点按分段端点对 `(p0,p1),(p2,p3)…` 切边、奇数点回退连续路径，嵌套点表始终连续切（与 `drawlint._wire_segments` 同口径，不再产生段间假对角障碍边） | 供 `edit apply` 补线、`patch_pin`/`insert` 补线与 `moveblock` 重画障碍场消费（`draw apply` 整图落图不经此函数）；`boxes` 恒空，`ac._wire_segments` 落点/T 接占用判定未随之改动 |
| **`edit preview / edit apply`** | [`cli.py`](../src/boardwise/cli.py)、[`core/changeplan.py`](../src/boardwise/core/changeplan.py) | ChangePlan 预览、前置条件、执行、回读、后置条件与失败保留现场 | 写操作必须另获授权、工程白名单和 pageUuid；plan 可执行不等于视觉通过 |
| **位姿-only `sch.modify_primitive`** | bridge 动作目录与 [`docs/bridge.md`](./bridge.md) | 在受控局部调整中修改器件位置/旋转/镜像，不修改 BOM 属性 | 只写位姿；移动后导线仍需 moveblock 等机制处理，不能假设宿主会保持连接 |
| **ATTR `sch.move_attribute` / `PlanAttributeMove`** | [`core/changeplan.py`](../src/boardwise/core/changeplan.py)、[`test_534r_attribute_moves.py`](../tests/test_534r_attribute_moves.py)、[`tasks/shared-platform.md`](../tasks/shared-platform.md) §053R/053U | 对 part reference/value、wire net 与 flag net ATTR 做受控坐标、rotation/alignMode 调整（flag 用 `owner:{kind:"flag",index}`，仅 v1 `net` 水平姿态）；version 2 仅可在 wire/net 上控制重复网名可见性 | 必须唯一解析父图元和实际行，完成探针核对；不能清空网名或隐藏必要的可见去向。V3 已停止支持，真机以 V4 为准 |
| **`draw explain`** | [`commands/drawexplain.py`](../src/boardwise/commands/drawexplain.py)、[`test_652_draw_explain.py`](../tests/test_652_draw_explain.py) | 离线只读 `--summary`、`--net`、`--part`、`--from/--to`；查询同网/串联/并联/无关系/未知，支持 source-id 与多板 `--board` | 是 agent 的事实查询，不是布局决策器。`unknown` 和 unproven 不得被改写成已连通 |
| **`draw v4-facts`** | [`engines/v4facts.py`](../src/boardwise/engines/v4facts.py)、[`cli.py`](../src/boardwise/cli.py) | 从 V4 folder project 提取页证据、电源轨、接口、开放问题，可派生 CircuitSpec、PresentationSpec seed、profile book | seed **不是功能分岛**；跨页连通、方向、电压和总线成员仍需 agent 判断，不能自动补齐 |
| **P1 原生证据（离线 API）** | [单元与图元](../tasks/p1_units.md)、[旗标与页内事实](../tasks/p1_page_facts.md) | `native_unit_bindings` 逐放置核对；`flag_facts_from_board` 供 `enrich_circuit_spec` 使用；`collect_page_layout` 保留每页图幅、零段及标签锚点 | 多符号不代选，多放置不压平；缺图幅不补 A4。单元匹配不是姿态校准，也不证明可画、可写回 |
| **P3 旗标占位与求解预算（离线 API）** | [单脚投影](../tasks/p3_native_flag_projection.md)、[预约与改尾](../tasks/p3_flag_replay.md)、[旗脚实接](../tasks/p3_rail_contact.md)、[多脚轨首段](../tasks/p3_rail_stems.md)、[编译预算](../tasks/p3_draw_budget.md)、[拒因](../tasks/p3_diagnosis.md) | `flag_glyph_box` 按原生脚尖投影；`drawcompiler` 用现有旗位梯子复核引线、余量和现场预约。先看 `CompileResult.truncated` 与 `stop`，再看 `ok` 和已验候选 | 同形地旗不等于同网，同名也不能证明实接。预算是协作式停止，不是响应时限；截断不等于无解，当前排列超框也不是全局下界。机器通过不能代替逐脚和视觉验收 |

### 当前主路径应优先复用哪一个？

局部移动优先顺序：

1. `draw move-propose` 写语义工作单；
2. `edit plan --move --work-order` 生成 ChangePlan；
3. `moveblock` 判目标与逐脚后置条件；
4. 经授权才 `edit apply`；
5. `sch.netlist` / `draw lint` / `export.render` / 独立视觉。

**只有这条链无法表达时，才讨论新工具。** 例如当前没有通用 `isolate` / `attach`命令，不能用 `moveblock` 的成功移动冒充语义拆岛/接岛已完成。

## 3. 数据与执行合同：必须复用，不能另造模型

| 合同 | 职责 | 使用边界 |
|---|---|---|
| [`CircuitSpec`](../src/boardwise/core/circuitspec.py) | 器件、网、NC、开放接口、连接等**电气事实** | 不塞功能分岛、阅读方向或视觉偏好；开放接口需要显式事实，而不是让几何器猜 |
| [`PresentationSpec`](../src/boardwise/core/presentationspec.py) | 功能模块、islands、mainPaths、旗/文字/侧向等**表达语义** | 是 agent 的语义输入，不是让编译器无限扩算法的许可证；多 group assembler 仅覆盖已入库的合成两组回归，不承诺任意多组页面 |
| [`LayoutPlan` / `PageLayoutPlan`](../src/boardwise/core/layoutplan.py) | 器件、导线、旗、标签、文字、岛戳、几何/provenance | 可用于机器检查与预览；`draw plan --layout` 只接受 PageLayoutPlan，单 module candidate 走 candidate 路径 |
| [`ChangePlan`](../src/boardwise/core/changeplan.py) | 受守卫局部变化、pre/postconditions、route、工作单关联 | 是 automatic 与 agent-adjusted 的共同执行合同，不应再建第二套 move executor |
| [`lcedaapply.py`](../src/boardwise/engines/lcedaapply.py) | 把既有 draw-module ChangePlan 翻译成官方 CLI 的封闭动作模板；写前核对工程/页 UUID，放件后逐脚回读，再进入导线阶段 | **只有内部 API，没有公开 CLI verb，也不自动选择 session/page**；保存默认关闭，超时/断连为 `unknown`，不得自动重试；只接受空 baseline 离线计划，声明 baseline 在官方 geometry 与 census 形状统一前具名 `UNVERIFIED_BASELINE`，不写第二套 census；布局与网表判断仍来自既有编译器和 ChangePlan |
| `PlanIsland / PlanMove / PlanWireOp / PlanAttachmentOp / PlanAttributeMove` | 组移动、导线操作、附件去向、ATTR 操作 | 属于 ChangePlan 的局部操作，不是新的功能分岛模型；`PlanMove` v1 只平移，v2 才写 `moveVersion: 2 + to.rotation` 并只支持单未镜像器件旋转；`PlanAttachmentOp` 有 700R 合同、700S1 简单规划、700S2 离线 after 和 700T 受守卫执行；无有效 proof 仍拒绝 |
| [`SymbolProfile`](../src/boardwise/core/symbolprofile.py) | 实测 body、pin tip、方向、长度、文字锚、合法姿态 | 必须实测并做方向一致性校验；raw Rotation 与 body/tip 冲突时以几何事实为准 |
| [`NativeSymbolArt`](../src/boardwise/engines/svgpreview.py) | 按 `symbol_ref + rotation + mirror` 注入实测原生 SVG | **独立于 SymbolProfile**。精确姿态缺失时 renderer 拒绝同符号部分回退，不能把方框当原生图 |
| `route = automatic / reference-replay / agent-adjusted` | 记录来源 | 不是质量等级；agent-adjusted 仍须全部 guard 与视觉验收 |

## 4. 回读、渲染与证据资产

| 资产 | 用途 | 必须遵守的限制 |
|---|---|---|
| `doc.list` | 工程、板、页身份和活动焦点 | R1 先核工程名、uuid、页名和现场，不能只靠拓扑相似度 |
| `sch.readback` | 页内器件与关键属性 | `unreadable/problems` 非空时不能继续当可靠输入 |
| `sch.geometry` | 器件、导线、文字、图幅、bbox | 有些段可能不可用；缺读数不能当“没有” |
| [`sch.place_wire`](bridge.md) | 按返回的 primitive ID 回验请求路径。宿主合并导线时检查全部线段及端部延伸的网名 | `readback.merged` 只描述该导线的回读。整页仍按源网表逐脚核对，离线回归见 [connector 测试](../connector/tests/572b-readback.test.mjs) |
| `sch.component_pins` | 实测 pin 坐标、编号、名字、Rotation、PinLength | profile 标定的基础，可与 body/tip 推导交叉验证 |
| `sch.netlist` | 编辑器自己的工程级网表 | 不用字符串网表代替逐脚分区；注意工程级视角与 host 自动命名 |
| `export.render` | 宿主文档 PNG/SVG/PDF，最终视觉证据 | 传 pageUuid；viewport screenshot 不能代替 document render |
| `sys.get_document_source` | 页源记录与图幅补充事实 | 可能截断，截断处不得解释为属性不存在 |
| `sch.list_attributes` / `sch.move_attribute` | 页属性行读取与受约束属性写（含 053U `valueVisible` 显隐） | `sch.move_attribute` 只写 `x/y/rotation/alignMode/valueVisible` 白名单并核 `parentPrimitiveId`/`key`/`value` 身份；`valueVisible` 严格布尔且宿主须能读回 `getState_ValueVisible`；`draw apply` 隐藏值行现走此通道，不再整页覆盖 `sys.set_document_source` |
| `canvas.highlight` | 给 agent 标出待审器件/区域 | 先核当前焦点和 uuid 解析结果 |
| [`svgpreview`](../src/boardwise/engines/svgpreview.py) | 离线 LayoutPlan 诊断预览、文本/keep-out/native art | 默认 body/pin 是诊断层，不等于宿主外观；缺 native art 或文字锚时不得称完整视觉 |
| [`render_symbol_svg`](draw.md#source-symbol-preview) | 从单单元符号 JSON 画出矩形、折线、多边形、圆、三点弧、引脚及可见文字，支持四个直角姿态和镜像 | [712A 复核](verification/712a/REPORT.md)。配色、线宽、字形为诊断样式。多单元合并视图拒绘，禁止作为 NativeSymbolArt 注入 |
| [`render_schematic_svg`](draw.md#standalone-page-preview) | 离线复现单张 `.esch2` 的图框、单单元符号、导线、显式接点和可见文字 | [712B 同尺度对照](verification/712b/REPORT.md)。不含标题栏表格和精确宿主样式。需另查逐脚连通和视觉质量 |

## 4. 回读、渲染与证据资产（续）

`doc.list` / `sch.readback` / `sch.geometry` / `sch.component_pins` / `sch.netlist` / `export.render` / `sys.get_document_source` / `canvas.highlight` 的边界与 `svgpreview`、`render_symbol_svg`、`render_schematic_svg` 的用途见[`docs/draw.md`](draw.md) 的 Source symbol preview、Standalone page preview、Preflight、Acceptance 与 Native-apply 小节；本机实际读回要求先核 `doc.list` 的工程/页身份，viewport screenshot 不能代替 document render。

| **官方 LCEDA CLI 适配（[`lceda_cli.py`](../src/boardwise/lceda_cli.py)）** | `lceda status` / `preflight` / `drc` / `netlist` / `render`。原生 DRC 取 PCB cached / fresh 或原理图 fresh；另可读 Protel2 和原生 PNG。 | assembly 层，封闭只读。`boardwise.lceda-cli-evidence/1` 保留 invocation、transport 与预期 UUID 核验；`source=lceda-cli` 与 bridge 证据不混。缺答案或 `incomplete` 不得当作无发现。见 §6.17 与[验收摘要](../tasks/lceda_cli_acceptance.md)。 |

### 本机工具与证据（2026-12-05，均非发布）

- **本机 DSH beta**：`boardwise-dsh 0.6.5-beta.700an.2`（desktop profile，绑定独立后端 `outputs/beta/700an-20261205/backend`，不读 PATH 旧 0.6.3）。安装与真 DSH 读数在 `outputs/beta/700an-20261205/INSTALL.md`（本地产物路径，不写 Markdown 链接），逐次计时在同目录 `outputs/beta/700an-20261205/performance.json`；“只限 4 器件单岛 RC 后端 compile、不是视觉通过、不是可迁移包”的边界写在同一份 INSTALL.md 与本线任务书 [`tasks/700ap_dsh_beta.md`](../tasks/700ap_dsh_beta.md)。
- **官方 CLI 事实盘点**：[验收摘要](../tasks/lceda_cli_acceptance.md)（能力、命令面与未验项）；adapter 合同 [`tasks/lceda_cli_readonly_adapter.md`](../tasks/lceda_cli_readonly_adapter.md)、[`tasks/lceda_cli_target_contract.md`](../tasks/lceda_cli_target_contract.md)；传输接线 [`tasks/lceda_cli_transport.md`](../tasks/lceda_cli_transport.md)；[网表迁移](../tasks/lceda_cli_netlist_file.md)、[多页 ZIP 选图](../tasks/lceda_cli_render_zip.md)。

### 可直接学习的历史证据

agent 工作单闭环、P44 人工/agent 联合座位、P42 native art、P108 独立验收、moveblock 边界、700Q 反例与 P5 决策的原始证据指针，以及 713A–717K 逐批历史流水，原文在 [历史归档](archive/draw-manual-and-index-history-2026-12.md)。本页只保留当前可复用资产与边界；历史证据不作为当前验收。P5 agent 功能分解决策见 [docs/p5-agent-decision.md](p5-agent-decision.md)。

## 5. 编译器与检查器的正确位置

### 5.1 编译器与规划器转向减重、只保留必要护栏（2026-12-27 轻量化裁决）

- 整图主决策是 **Agent 的紧凑座位与拓扑提案**（`agent-adjusted`），不是自动编译器的多轮规则猜测。紧凑座位提案尺度：去耦电容距对应供电脚 30–60 单位（目标 35–50，按中心到供电脚尖端计）、同功能组间距 40–80、相邻 IC 中心距 100–150；端接电阻靠近总线（相距 ≤50），TVS 二极管 `pin1` 朝母线挂外侧（GND 旗朝外），信号对（CANH/CANL、PHY 对、TX/RX 对）两端垂直顺序保持一致避免总线交叉，本体净距与引脚出线方向保持物理合理（LW5-SOFT 起模型文字框不再触发 `_al_place_parts` 挪位）；布线后 `_al_nudge_text_crossings` 对一端锚定在引脚尖端/旗锚点、另一端接同网铜线的穿字引线做锚点固定的有界正交平移/小绕行避让（出脚方向优先，零新增拒图）。
- `draw plan --agent-proposal` 产直译 `draw-module` 交 `draw apply` 执行回读；`draw compile` 只给可选初始草稿。**直译已实现（LW1-CORE）**：由 `drawapply.agent_direct_plan`（`src/boardwise/engines/drawapply.py`）承担，彻底绕开 `module_plan` 千行改写：
  - **纯直译路径（含无标签与带标签布局，均不回退 `module_plan`）**：`layout.segments` 1:1 映射为 `PlanDrawWire`（`net`/`points` 原样不改写，`label_wire_indices(layout)` 命中的标签载线 `purpose=LABEL_WIRE_PURPOSES[1]` 即 `"the wire that carries this net's label"`，其余线段 `purpose=""` 内部线不具名（ruling A），不做 label carrier 改写、不做 drop/split，`from_pin` 仍按 pin 尖端精确匹配填 `<specId>.<pin>`）；`layout.power_symbols` 映射 `PlanDrawFlag`（复用 `flag_kind` 与 `on_pin` 匹配）；位号用同一 `assign_designators` 池分配、`PlanDrawPart` 与 `module_plan` 同款字段（`lcsc`/`device_uuid`/`value`/`value_key`/`value_visible`/`symbol_hash`/`pins` 偏移）；`islands_from_circuit(..., book)`、`_preconditions`、`_postconditions`、`source_digest` 与 `PlanDrawBaseline` 均复用原 helper；调用方 `notes`（CLI 已把 `plan_s01_notes` 即 `islandlayout.ISLAND_PAGE_KIND` 与 `pageframe.keep_out_note(...)` 放进 `plan_notes`）原样透传进 `change.draw_notes`，标题栏 keep-out 不丢。
  - **标签载线与原生 `Name` 移动（不回退 `module_plan`）**：`layout.labels` 非空也不回退 `module_plan`，标签载线由 `label_wire_indices` 标 `purpose` 并用 `attributeMoves` 落原生名（`textPlacement: native-attr` 时经 `_native_attribute_moves` 产出标签 wire/器件 part 移动，其余沿用 `_automatic_pad_moves`），agent_direct_plan 的非隐藏标签 wire 移动带 rotation=0, alignMode=3（竖直载线标签落图后也转水平）；非地旗另追加 `owner_kind="flag"`、`moveVersion=1`、`role="net"` 的 `Name` 水平移动（`rotation=0, alignMode=3`，`x/y` 取 `textmetrics.flag_name_box(..., rotation=None)` 水平字盒左下角，旗主轴水平时字盒放在 glyph 沿水平远端外侧）；543I `native_carrier_problems` 在离线出口检查可见 `native` 标签字盒越出载线段/出图幅，非空即抛 `DrawPlanError` 在离线拒，绝不放进真机；`draw apply` 读属性带 `pageUuid`+`parentPrimitiveId` 过滤后调 `sch.move_attribute`，旗 `parentPrimitiveId` 优先取放置回执 `primitiveId`/`uuid`，缺失时按本页 `ComponentType=="netflag"` 组件 `(x, y)` 精确唯一匹配；wire 标签回执父 id 缺失或合并后行不唯一时，按 `sch.geometry` 父导线折线与计划载线共线重叠（>5 单位）+ 网名一致且未被本次其它移动占用的候选精确唯一兜底（不唯一照旧报错不猜）（预检 already-in-place 同样按 `parentPrimitiveId`+`Name`+坐标/`rotation=0`/`alignMode=3` 判重）。
  - **去掉内部重复 `module_plan`**：`plan_agent_adjusted_layout` 内部不再调 `_al_module_plan` 试跑，`cli.py` `_cmd_draw_plan_agent_proposal` 也只调一次 `drawapply.agent_direct_plan`（保留 `except drawapply.DrawPlanError` 拒图分支），不再传 `candidate_index`/`label_stubs`/`keep_names`。
- **模型文字框软参考、不当布线硬墙**：`_al_build_field` 已删除 `tboxes` 循环与他网旗名 `row` 框循环——布线障碍只保留器件 `body`、`keepouts`、`baseline_boxes`、旗 `glyph` 外扩、`baseline_geometry` 的 `avoid.boxes`、额外碰撞墙 `extra_boxes`，以及异网 `blocked` pins、`pin_lines` 与异网铜线 `edges`。`_al_commit_segments_tx` 与 `_al_check_new_segments` 已去掉 `text_consistency_problems()` 调用，`_al_place_flag_for_pin` 中 `poly is None` 直接 `ok_flag=True`（旗位合法性仍由 `_al_flag_respects_pin_exits` 和旗 stub 的 `segment_problems` 把关），`_al_place_labels_for_net` 也不再追加文字一致性毒化，标签桩提交与主铜线一样直接走 `_al_commit_segments_tx` + `segment_problems`（不再传 `no_intersect_existing=True` 单独禁碰一切既有导线，合法异网纯十字交叉放行，T/L 端点搭接、平行重叠、异网脚/本体/keepout/旗标碰撞仍硬拒）；标签候选沿引脚出脚方向 `u_out` 直出并沿同一 `u_out` 轴布置水平载字段（无 Z 型垂直横拐，不沿脚排方向朝邻脚走），并检查脚尖/引脚首段不压异网脚线；`netPolicies` 普通标签网可用 `{"policy":"label","labelLength":N}`（`N` 为正数模型单位，可选）指定首选直出标签桩长：仅把该长度的直出候选排在最前、受阻仍按原候选顺序兜底，不指定时与 `"label"` 完全一致；用于相邻窄脚距竖直标签上下错开防蓝字互叠。`netPolicies` 支持 `local-label` 字典格式 `{"policy":"local-label","groups":[[...],[...]],"exitPins":[...]}` 显式声明各局部同名标签组的引脚分组（可选 `exitPins` 长度须等于组数，元素为对应组内引脚 `REF.PIN` 或 `null`；指定时只用该指定脚放标签出口桩，不指定时按坐标 `x,y` 字典序自动挑出口脚。出口标签桩为沿 `u_out` 纯直线、不得压同网其它脚尖或已落同网线，且与同网其它标签盒间距 ≥25；标签 `tail` 段末端与内部 T 触碰保护在 `_al_connect_options` 事务内当场回滚换走廊）；失败时汇总实际提交候选的去重问题类型计数与前 4 类典型原文（全部被几何预过滤跳过时如实说明），不再只回最后一个候选的拒因。`segment_problems` 查正交非零、出框、keepout、穿本体/基线本体、碰异网脚、压 pin line、碰异网旗锚点及穿异网旗 glyph 内部；导线间只拒同向平行重叠与端点 T/L 接触，允许交点严格在双方线段内部的异网纯十字交叉（`_al_compute_junctions` 只对同网线段生成连接点，异网交叉不加 junction，立创中不导通）；本网络旗的自身引线豁免几何审查。
- **投影直连 T 接 + 绕路比上限（治小耳朵与反向大 U）**：往既有同网干线接线时，`_al_projection_targets` 计算 pin tip 落在干线段内部的正交投影点 `(tip.x, y)`/`(x, tip.y)` 并排在候选锚点最前（先按与 pin 出脚方向共线的投影，再按到 tip 曼哈顿距离；经典端点/中点锚点随后兜底，pass 0/1/2 `max_targets` 为 4/6/8）。所有 `route_orthogonal` 采纳处（`_al_find_route`、`_al_connect_options`、`_al_place_flag_for_pin` 绕线兜底）都过 `_al_manhattan_detour_ok`：绕路量距计入两端 stem 的完整脚尖到脚尖路径长度，铜线绕路比采用单档 `ratio=1.6, slack=40.0`（各路径只跑这一档，无 `1.25`/`1.6`/`2.0` 多档阶梯与 `last_resort` 追加档，采纳时记录单档绕路说明，全部失败才报 `unroutable_net`），并做闭环检查、成环即回滚不采纳。`plan_agent_adjusted_layout` 保持**单次规划 pass（range(1)、单轮预算 35s、外层不再第二次整页重跑）**；`_al_place_flag_for_pin` 优先沿旗自身 `u_out` 方向做单档 `glyph_only` 搜索（只避旗 glyph 图形与物理/电气障碍，不把文字框当硬墙），A* 引线兜底最多尝试 8 次，并保留温和版 `_al_flag_respects_pin_exits`：只要求候选旗 glyph 图形本体不挡其它引脚尖端向外 2–20 单位的出线口（不把旗文字框当硬墙），避免先放的电源旗把相邻信号引脚的出线嘴堵死。`router.py` 的 `Router.route` 跳过每次全走廊反向 Dijkstra 预场（直接使用标准 Manhattan A*，避免预场误拒），`_al_build_field` 将异网铜线折点加入 `blocked` 以避免 A* 踩到异网端点造成短接。
- **座位与文字框物理化减法（LW5-SOFT）**：① `_al_part_geom` 的 `value` 文字框保持 `textmetrics.symbol_rows` 按实际 `value` 算出的自然宽（删除 `profile.title`/`mpn` 的 `min_w` 虚增，18 位 MPN 曾把 `120Ω`/`51uH` 撑成 60–85 宽而诱发自挪位与藏值；`reference` 两位位号宽度保护保留）；② `_al_part_conflicts` 删除全部 4 段模型 `text_boxes`/`pin_boxes` 硬冲突（文字框出框/压 keepout、本方文字框压他方 body、他方文字框压本方 body、text/pin row 两两互叠），一字不动保留物理与引脚安全项（本体出 `page_box`、压 `keepouts`/`baseline_boxes`、相邻 `body` 净距 `<8`、pin tip 出框/撞 baseline/重合/落入他方 `body` 内部及他方 pin tip 落入本方 `body` 内部）和用户锁分支；③ `_al_place_parts` 非锁件在 `search_radius` 内找不到物理间隙候选时，不再返回 `problems` 触发非锁 `unsat_placement` 拒图，而是直接用提案原坐标 `(px, py)` 构造 `chosen` 落位并向 `notes` 记 `soft: <pid> placed at proposed seat despite physical clearance (...)`（`adjustments` 不记假位移；用户锁分支保持原硬保护）；④ `_al_flag_respects_pin_exits` 补查候选旗 `glyph` 内域不被已提交铜线（含先放下的同网旗 stub）穿过，在候选阶段跳过坏旗位，防止后放旗框套住先落铜线触发终闸 `wire-through-body`（只筛候选、零新增拒图）。
- **终闸只留 5 类电气/物理硬底线，模型洁癖全部软记录**：`_al_gate_violations_split` 的 `refusing` 只含 `_al_rd` 的 `KIND_NETLIST_PARTITION`（`netlist-partition-mismatch`）、`KIND_NC_PIN_CONNECTED`、`KIND_WIRE_THROUGH_BODY`、`KIND_OUT_OF_PAGE`（含图框/标题栏 keepout）、`KIND_USER_LOCK_VIOLATED`；旧 `pin-text-press` cap 逻辑和 `drawcompiler` 惰性 import 已删除。其余 `hard_violations`（`text-on-wire`、`text-overlap`、`pin-text-press`、`dangling-wire-end`、`collinear-wire-overlap` 等）全部进 `tolerated`，在 `_al_build_layout` 以 `soft: ` 前缀写进 `layout.notes`、`result.notes` 与 `layout.evidence.notes`；`ok=True` 判据为这 5 类硬项为空 + `_al_net_name_problems(layout)` 为空 + rail 标签泄漏为空，`layout.evidence.hard_violations` 只放真正 `refusing`。
- **底线不丢与真机验收分工**：器件脚号与 profile 实测、网段 `net` 名一致性、布局与电路器件集合一致、符号 `geometry_hash` 与旗类型一致、LCSC/`deviceUuid`+`libraryUuid`/`value` 存在性仍在 `agent_direct_plan`/`draw apply` 守卫中保留。降级为 `soft:` 的模型文字压线/重叠等由真机原生 PNG 视觉自审把关；电气连通与短接真假由落图后**宿主保存 → 关工程从磁盘重载 → Protel2/网表逐脚核对**裁决，`draw lint` 只作轻量参考。文档随改动同步更新。

- **`draw apply`（bridge 链，`src/boardwise/cli.py` `_draw_apply_flow`）写入/回读、计时与超时口径（LW7-APPLY-SPEED，离线 fake 验证）**：
  - **铁律守卫全部保留**：`doc.list` + `sys.identity` 焦点核对（仅初始焦点不在目标页时补 `doc.focus`/`doc.list`）、写白名单/daemon 守卫、S-01 图幅仍只读 `sys.get_document_source` 读图幅属性（不用 `--page-box` 顶替）、空页/`expect-census`/digest/库几何守卫、`already_applied` 幂等判重、跨页位号池与 findings 基线；放件后**拉线前**仍读 `sch.geometry` + `component_pins` 做 `device_identity_problems`、`value_problems`、`placement_problems` 硬闸（脚位超半格容差照旧 exit 3 `verification_disagrees` 零拉线 fail-stop）；拉线落旗后仍读独立 `sch.geometry` + `sch.netlist` 跑 `postcondition_problems` 双证连通与旗数核对、`census_items`/`range` 范围守卫与 `new_findings` 闸（ERROR 必拦、WARN 需 `--force`），最后 `sch.doc.save` 与 `--render`/`--out` 触发的 `export.render`。
  - **脚坐标单次运行缓存（`component_pins` 2N→N）**：`read_pins` 按 `(primitiveId, pose=(X,Y,Rotation,Mirror))` 缓存本次 apply 已实读的引脚坐标；写线前那一轮对刚放下的器件全新实读（缓存为空），末尾验证轮对 `primitiveId` 与 pose 均未变的器件复用缓存，不再为同一器件发第二轮 `sch.component_pins`（画线、落旗、写 `Value`/`valueVisible` 不移动器件脚）。脚位检查函数 `_compare_pins`/`placement_problems`/`postcondition_problems` 原样照跑，返回的 `pins` 字典形状不变。
  - **`Value` 已一致跳过重写（5b）**：放完件先读一次 `sch.geometry`（同时解析放件应答缺 id 器件的 `primitiveId`，省掉原 `needs_ids` 额外补读的 `ids_geometry`），用原判据 `drawapply.value_problems` 精确预检——已一致的器件跳过 `sch.set_component_attribute`，`write.values[]` 如实标 `alreadyMatches: true, skippedWrite: true`（保留 `resolved/answered/applied/readBack` 等原字段且 `applied: true`）；放件后值不同的器件照旧写入（标 `alreadyMatches: false, skippedWrite: false`）。第 6 段仅在真发出过 `set_component_attribute` 时才重读 `placed_geometry` 做写后 `value_problems`/`valueReadback` 兜底，未写值时复用同一份放件后 `placed_geometry`（后续 `move_attribute(valueVisible=false)` 不改 `OtherProperty.Value` 与器件位姿）。`valueReadback.written` 原口径（已解析器件数）不变，另增 `alreadyMatches`/`skippedWrite` 明细可查。
  - **隐藏值改走 053U 属性安全通道，彻底去掉 `sys.set_document_source`（5c）**：`valueVisible=false` 的器件值行通过一次 `sch.list_attributes` 定位，再逐行调用 `sch.move_attribute` 写 `{"valueVisible": false}`（`expectedKey="Name"`、`expectedValue` 直接取 `list_attributes` 的 `row["value"]`（宿主常为 `"={Value}"` 公式串），排除 `={Designator}` 设计位号行，器件全部 `Name` 值行都处理，已读回 `false` 的行跳过写并计 `skippedAlready`）。不再做 163KB+ 整页源码读出/改写/灌回，也不再做隐藏专用 `doc.focus`/`doc.list` 切页（`sch.move_attribute` 自带 `guardPage(pageUuid)` 且连接器按页 `getAll()` 寻址、核身份、用 `get()` 回读 `ValueVisible`）。**首写前一次性预检全部目标行存在且含 `valueVisible` 字段**：`row_missing`（`value_visibility_row_missing`）与 `unflagged`（`value_visibility_unflagged`）在**零属性写、零源码覆盖**下 exit 3 `unknown` 停在拉线前（比旧版先写其余行再拒更干净）；写回未确认/超时/连接器不支持属性 API 均 fail-closed exit 3 `unknown` 停拉线、不保存、不回落 `sys.set_document_source`。**前提：活页连接器已具备 053U `sch.list_attributes` / `sch.move_attribute`（含 `valueVisible`）**。`write.hiddenValues` 原字段全保留（`channel` 更新为 `sch.move_attribute...`，`readBack` 取值 `confirmed`/`already`/`row_missing`/`unflagged`/`differs`/`unreadable`），另增 `moves`（逐行明细）/`movesWritten`/`skippedAlready`。
  - **逐步与分阶段计时（纯增量字段）**：`steps[]` 每条新增 `ms`（int，≥0，该次桥接 RPC 耗时毫秒，成功与失败记录均带，不改 `_edit_step` 以免影响 `edit` 链）；顶层报告新增 `stageTimingsMs`（固定 9 键 `preconditionsMs`、`partsMs`、`attributesMs`、`pinReadbackMs`、`wiresMs`、`flagsMs`、`verifyMs`、`saveMs`、`renderMs` 的墙钟毫秒累计，含段内离线解析/比较，所有 `done()` 出口均写入 `--json`）。`durationMs`、`outcome`、`reason`、`ok`、`write.*` 旧键含义不变。
  - **超时/断连与取消口径、外层超时建议**：Python `BridgeClient.call` 本身**不设客户端 WebSocket 读超时**（死等 daemon 回包直到 socket 断开）；daemon 按 `src/boardwise/bridge/protocol.py` `timeout_for(action)` 给单动作预算：`sch.place_component`/`pcb.place_component`/`place_cbb` 60s（`PLACEMENT_TIMEOUT`）、`export.render`/`export.screenshot` 60s（`SCREENSHOT_TIMEOUT`）、`sch.delete_primitives` 150s（`DELETE_TIMEOUT`）、`export.fab` 240s、其余默认 30s（`ACTION_TIMEOUT`——包括 `place_wire`、`place_power`、`set_component_attribute`、`move_attribute`、`component_pins`、`sch.geometry`、`sch.netlist`、`sys.get_project_file`）。daemon 超时/断连回 `BridgeError("TIMEOUT"/"DISCONNECTED")` 时 `steps[].unknown=true`：① 放件 `unknown` 原有单次 `sch.geometry` 落地核查（已落则继续、未落 exit 3 `place_unanswered` 不重试）不变；② `Value` 写未应答不重试、由 `valueReadback` 裁决不变；③ **拉线/落旗循环新增 `unknown` 硬停**：任一线/旗写入 `answered is None and records[-1]["unknown"]` 立即停止后续盲写，`reason` 分别为 `wire_write_unknown` / `flag_write_unknown`，已发写入尝试（含超时这条 `ok:false, unknownOutcome:true`）如实写入 `report["write"]["connections"]`，`outcome="unknown"`、exit 3、不清理、不保存（修掉旧版一条线 TIMEOUT 后仍把 45 线 26 旗全部盲写一遍的缺陷）。pit 32 共线/搭接合并导致连接器报 `CONNECTOR_ERROR`（`unknown=false`，宿主已把多段并成一条更长折线）仍照旧允许进入末尾双证 postconditions 裁决，不误杀。所有正常 `done()` 出口都会落盘 `--json`，但**若调用方脚本用 `subprocess` 外层 `timeout` 直接杀进程，被杀进程来不及写 `--json` 报告**：外层调用超时务必给到 **≥900s（建议 1200s）**，并用 `stageTimingsMs`/`steps[].ms` 读慢段，禁止再用 420s 之类内层超时腰斩正常 `draw apply`。本批未做真机 bridge 实测（`allow_bridge=false`），真机落图仍需岳授权后按「写→保存→重载→Protel2 逐脚 + 原生 PNG」闭环验收。见 [lw7-apply-speed 报告](verification/draw-lightweight-overnight/lw7-apply-speed/REPORT.md)。

- **终稿前同网图论清理、旗框软避让与有界穿字平移（LW4-SEG，全部零新增拒图、带回退）**：`_al_build_layout` 在构造 `LayoutPlan` 与计算 junctions 前原地调用 `_al_finalize_segments_graph(ctx)` 与 `_al_nudge_text_crossings(ctx)`：① 同网原子边按全部折点/锚点拆分去重，剪掉非锚点度1悬挂尾（有标签网络只去重合并、不剪尾），非保护度2顶点只做直线共线合并（不跨 90° 拐角），并以引脚尖端+旗锚点+标签锚点+额外结点的连通分区等价做并查集断言，不等或异常即回退该网原段并记 `segment-clean-skip: <net>`，成功记 `segment-clean: removed N redundant sub-segments`；② `_al_place_flag_for_pin` 将直贴与绕线兜底候选搜索复用进单一 `_search_flags(mode)`，按 `clean → glyph_only → original` 三遍制尝试，每遍用 `_al_flag_box_conflicts`（`clean` 查 glyph 互叠>2/压本体>4/row 间距<1/row-glyph 互叠，并软偏好旗 `row` 与 `reference` 位号框间距 ≥4（`_al_box_gap(row, rb) < 4` 换下一候选，`ref_boxes` 取自放旗前已填入 `ctx.texts` 的 `kind == "reference"` 框，未声明该姿态文本锚点的 profile 不产生模型位号框）及相邻旗 `glyph` 呼吸距 ≥3（`_al_box_gap(glyph, g) < 3` 换下一候选，GND 等无 `row` 旗同样检查）；为防新 `clean` 选位挤占后续铜网走廊导致整页新拒图，`plan_agent_adjusted_layout` 在收紧 `clean` 尝试于旗放置后仍被拒（非旗前 `unsat_placement`）时，用改前 `clean` 判定（`clean_extra=False`，与改前分支逐字等价）带全新时间预算有界回退重跑一次完整规划，成功记软 note `flag-clean-soft fallback: ...`，回退也失败则返回首次结果；`glyph_only` 仍只查 glyph 互叠与压本体，`original` 不加新限制）软偏好干净旗位，候选回滚到该 mode 起点且 `original` 兜底保证原本能放的旗仍能放；③ `_al_nudge_text_crossings` 分两阶段做有界穿字平移：第一阶段对两端非引脚/旗锚点且仍落在同网其余铜线上的内部桥接直段（长≥20）尝试垂直平移 `delta∈(±5,±10,±15,±20)`（封顶 30 段、≤1.0s）；第二阶段对恰好一端属于该网引脚尖端/旗锚点（固定端 `P_fix`）、另一端不在任何锚点且仍落在同网剩余铜线上的穿字直段（长≥15），按 `delta∈(±5,±10,±15,±20)` 生成自由端目标 `P_free'`，引脚端先沿 `u_out=_al_pin_out` 走出脚短线 `L0∈(10,15,20,22,25)` 再经正交 L 拐角接至 `P_free'` 或回接原自由端 `P_free` 的小 Z 绕行，旗端用短正交 L/回接折线并将该旗 `flag_info` 下标作为 `own_flag_index` 传给 `segment_problems`；两阶段统一要求 `_al_compress` 后每段严格正交非零、链长≤`|P_fix-P_free'|` 曼哈顿距离+20、`segment_problems` 空表、`_al_protected_partition` 锚点连通等价且全局穿字配对数严格减少（第二阶段封顶 20 段、独立 ≤0.8s，两阶段均不超 `ctx.deadline`），共享同一快照异常整体回滚，末尾照常 `_al_finalize_segments_graph` 清理，记 `text-nudge: reduced N text crossings`（两阶段合计减少数）及有第二阶段提交时的 `lead-nudge: reduced M text crossings`。三项都只写 `ctx.detour_notes` 软记录，不把内部文字/旗框重叠变成拒图硬闸；真机 Protel2 逐脚核对与原生 PNG 视觉自审仍按 §5.1 底线分工执行。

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
| 分压取样脚与旁脚重合 | `mainPaths[].attachments` 把取样脚放到分压中点时，若宿主异网引脚与任一端脚或中点重合，将宿主沿声明侧退出一个引脚间距，三段实线接到同一 T 结点。现有正常中点接法仍可用。无法形成合法支线时，整页编译回报冲突和调整建议。回归见 [脚位与 T 结点](../tests/test_draw_attachment_foreign_pin.py) 和 [编译拒绝回执](../tests/test_draw_island_attachment_refusal.py)。Test V4 候选已离线逐脚核对，原生整页视觉待验。[第一轮复核](verification/draw-stage1-review/REPORT.md) |
| 侧接器件挡住其他器件的接线脚 | `mainPaths[].attachments` 摆位按实测符号的合法姿态逐个检查侧接后的本体。已坐定器件的声明接线脚落在本体内部时，继续检查同侧姿态，耗尽时报告受挡的脚。Test V4 中 U4 让开 D3.2、C13.2，仍须逐岛重验穿体、压字与共线回叠。见[真实功率岛及侧移边界回归](../tests/test_draw_attachment_covered_pin.py)与[局部、整页对照](verification/draw-tap-occupancy/REPORT.md)。 |
| 整页同时遇到几何硬错与样式超限 | `draw compile` 在同一条拒绝中先列硬错总数、第一项的类型与对象，再列样式超限数及第一项实测值。需要所有明细时读引擎的 `RejectedCandidate.violations`。Agent 可据此回到具体器件和线段。见[混合拒绝回归](../tests/test_draw_island_mixed_refusal.py)与[Test V4 同一输入前后回执](verification/draw-mixed-refusal/REPORT.md)。 |
| 编译后岛块越出图框 | 拒绝回执逐边给出超量与达到该边最远处的岛。多个岛并列时列出前三个及剩余数。Agent 先检查这些岛的局部布局、同页摆位和标题栏。见[越界与并列回归](../tests/test_draw_island_overflow_guidance.py)和[原框拒绝回执](verification/draw-overflow-reading/combined.json)。 |
| 混合功能岛内的异网贴线与绕行 | `mixed-island` 在既有布线器中比较两种直角拐法，并在格点搜索时按相邻异网的平行投影长度计价。普通信号按端点跨度占用通道，已声明的直连主干优先。同一宿主的双信号端子可优先就近放置。三格是布线偏好，器件引脚附近仍可能更近。回归见 [test_draw_close_parallel_runs.py](../tests/test_draw_close_parallel_runs.py)。电机与蜂鸣器的原框对照见[测量记录](verification/draw-close-runs/verification.md)。逐脚与走线读数通过，真机文字及整页视觉待验。 |
| 越出图幅/标题栏禁地 | `out-of-page` 与 pageframe keep-out，不能放过 |
| 岛间距离与功能分区空间审计 | `check_page` 的 700AK 六项 soft evidence：`page_spatial_audit`、`page_min_drawing_gap`、`page_min_frame_margin`、`page_min_drawing_margin`、`page_frame_utilization`、`page_drawing_utilization`；复用 `_page_drawn_objects`，逐岛 role/parts/frame/最终 bounds，给最近对象精确距离和四侧余量。测试 [`test_700ak_page_spatial_audit.py`](../tests/test_700ak_page_spatial_audit.py)；compile JSON 与 pageEvidence 同步输出 |
| 岛间铜导线（700AN） | **硬拒，不是软度量**：先问两岛之间有没有铜——有则必须同岛，无则只靠名字，`mainPath` 不是例外。归属 `engines/pagecompiler.py`（页级 `flow.mainPath=true` 的模块间边在编译前具名拒绝）与 `engines/readability.py`（对声明与实际跨模块导体双硬拒）；回归 `tests/test_700an_cross_island_wires.py`；**未做全量或真机验收；RC 离线视觉已做且两候选均判废**，不得写成已验 |
| 网名竖排/载体不对 | `name-row-vertical`、`native-label-off-carrier`，不能放过 |
| 90° 无结点穿插 | `_proper_crossing` 可以识别；当前部分 island 编译还用 soft floor 限制比例，**agent 主导的新口径应把无结点 90° 穿插当诊断，不为零交叉绕大图；变更前必须单独裁决，不能静默放宽** |
| 180° 共线重叠 | 必须作为硬错误。700S2A 的 `collinear_wire_overlaps` 已覆盖异网/同网/反向/自回叠正反例，并由 move-after 显式合并；**旧 `readability.check` 不自动调用，不能宣称所有既有编译入口都有这道闸** |

特别提醒：endpoint 落在另一网导线上与 90° 穿插不是一回事；未声明 T 结必须拒绝。
同名不等于可以任意共线，异名也不等于 90° 就短接，最终要看铜连接和 junction。

## 6. 当前明确不能宣称已经有的能力（摘要）

1. **没有通用 `isolate` / `attach` 命令**：`moveblock` 的移动与 netlist identity 不是完整语义操作；没有自动完成 inspect → 拆/接 → check → render 的一条 agent 循环命令；**多 group archipelago assembler 只有有限合成证据**。

2. **NativeSymbolArt 不是所有符号/姿态的现成库**；没有精确姿态来源或限定等价证明时不得声称原生覆盖。180° 共线硬闸目前只由 move-after 显式调用，不能宣称旧 `check()` 或所有编译入口自动覆盖。

3. **`recompile-with-locks` 不是通用局部移动方案**（整 module 成员、镜像/非 360 旋转拒绝）；**编译 ok、ChangePlan 可执行、`route=agent-adjusted`、逐脚全通，都不等于视觉通过。**

4. **700R/700S1/700S2/700T 附件合同、规划、after 与受守卫执行**只覆盖已验证的简单形状与 replacement；无有效 after-proof 仍拒绝，无法唯一重证的受影响线既有 junction 与无 wire 直接脚附件未支持。**700V–700V3A 旋转不是通用 repose**（单未镜像普通器件、四分之一转、附件 `keep`，仅离线/fake 证据）；**700AF 共享干线、700AL 多器件共享 T、700AG 测量文字、700AH U5 平移、700AK 空间审计**的边界分别见 §2 表与 [`docs/draw.md`](draw.md) 对应小节；native/live/apply/整页视觉未验收。

5. **700AN 岛间零铜是编译前具名拒绝与检查器硬拒，不是已验收整页能力**：全量、真机与 native 渲染未覆盖；RC 两张离线候选已独立视觉复核并全部判废。**700AO（单模块内部网误发 port 标签）未开工**：RC 候选机器 ok、8 脚连通，但独立视觉判废（FILT 断头标签、C1 引脚不直出）；修好之前不得记自动整页、不得交付。

7. **700AF 的共享干线不是通用改网或真机执行能力**：只覆盖两种显式锚与 after 的声明 T；自动布线、任意 mid-span 接入、重复共线、异网结点仍拒绝，live/native 未验收；fake apply 由 700AL 覆盖。**700AL 只证明显式多器件共享 T 复合形状**：before T 必须同网同参与集唯一重证，任意 T、自动干线、多人旋转、真机和 native/最终视觉仍未覆盖。

8. **700AG 的文字行只补有测量的缺口**：rot0 数据不能外推 rot90/镜像；preview 的 measured box 不是 native export；U5 基线由 700AH 另批验收，本项能力本身不把 P5 整页/native 写成通过。**700AH 只证明一次 U5 离线平移**：不是所有岛的自由搬移；附件形状、目标占位、逐脚身份与视觉必须逐次重证，native/live/apply 仍未覆盖。

9. **700AK 是空间审计，不是自动布局优化或视觉签字**：它不改岛、不改 packer/排名，利用率是 bounding extent 而非真实占用/油墨覆盖率；要改善岛群座位仍需另批规格、布局与视觉验收。

6. **官方 LCEDA CLI 是主通道：只读、封闭、证据型**（岳 2026-12-07 裁）：`lceda_cli.py` 提供三种 DRC、原理图网表和原生渲染，**不暴露官方客户端的任意 JS `invoke`**、不产出 verdict、不替换离线模型；正常标签宿主 + 官方 4.1.123 下，直接 CLI 的 `b6fbe5be75b71b39` 页 **26 条原生 warn**（`state=failed`，**不得写成 clean**）；真实 DSH 在当前 `d87d88fe7344edee` 页 preflight complete、原生 DRC 为 0 项，只限该页（本地 `evidence/lceda-cli-dsh/REAL-CALL.md`）。

   PCB `260f9f1388330f3c` cached/fresh + groups 已验：cached 1 条网表不一致、fresh 0 项，两个 `checkedAt` 并列保留（本地 `evidence/lceda-cli-dsh/PCB-ACCEPTANCE.md`）。netlist、native render、review 消费三工具已验（2026-12-07）：`boardwise_lceda_netlist` 38,563 B / 2,792 行 Protel2（43 器件段/40 网络段）、`boardwise_lceda_render` 原生 PNG 281,796 B / 1191×846（SHA `82C1639B…C1E750`，视觉非空）、`boardwise_review_official_evidence` 合并 `report.officialCli` 独立节（capture 4,458 B、`verifiedAgainstReport=true`）、`boardwise_review_read` 支持 `section=officialCli`，`VERDICT_FIELDS_CHANGED=[]`，当时插件 23 个工具；报告仍 `incomplete`/76 ERROR，退出 0 = 证据完整读取、**不是 clean、不可投板**。证据 `evidence/lceda-cli-netlist/PCB1-ACCEPTANCE.md`、`evidence/lceda-cli-render/PCB1-ACCEPTANCE.md`、`evidence/lceda-cli-review/REAL-DSH.md`。Low 完整性标签宿主（树内 exe）注定失败，验收必须用正常标签位置或用户 Medium 会话启动；多 session 显式选择，不自动 open/stop/close/abort/切页，只碰任务书点名的 `test V4`。

- **2026-12-26 G02 盘点实测更正**（证据 `docs/verification/draw-gen-s1/G02/REPORT.md` 与 `tool_matrix.json`）：`eprj3gen` 公开函数只做后处理/审计（`sync-flags`/`snap-grid`/`audit-page`/`plan_label_placement` 等 8 个），**无离线器件/导线记录生成器**；`ChangePlan` `SUPPORTED_KINDS` 仅 6 种，通用 `place-component`/`add-wire` 实测抛 `ChangePlanError`，`LcedaApplier` 只收 `draw-module`；活页通用原子写仅有 bridge `sch.place_component`/`place_wire`/`place_power`/`place_netlabel` 等单动作原语（无跨件事务）。`audit-page` 两处⑦缺陷已在本地 main 修复（负 y 画布框映射；同 `lineGroup` 内部 T 接与显式 `JUNCTION` 并查，跨 `lineGroup` 无端点/无结点接触仍按既有契约不并，`tests/test_eprj3_audit_fix_1226.py` 16 项先红后绿与 2 变异钉住）；`draw lint` 缺 `--netlist` 时 4 项 `skipped` 仍 `exit 0`，不可写全绿。
- **通用单图作业手册**：责任绘图子代理全流程 SOP 与模板见 `docs/draw-agent-workflow.md` 与 `docs/draw-agent-templates/`（G04）。严禁裸拉 `lceda-pro.exe` 探针（见 `AGENTS.md` §0.2 与 `docs/draw.md` 事故禁令）。

## 7. 后续开发的标准动作

- 开工前已读 `boardwise` / `boardwise-draw` skill 与本文；用 `draw explain` / V4 facts / 宿主回读确认电气事实，写出必须共岛的功能拓扑与两岛之间有没有铜，选定现有工作单/检查/渲染路径；能复用就不新造。

- 做 agent 调整：先存 before（geometry/netlist/render/hash）；写语义工作单 → `edit plan --move` → `moveblock` 判目标与逐脚 → 经授权才写；重新 `export.render` 逐岛目检，记录 `agent-adjusted` 与未解决项，达到“够读”即停。

- 完成或停止一批：编译/检查、逐脚、视觉三项分开报；不把 90° 无结点穿插误报成短接，不放走 180° 共线或未声明 T；更新本文资产状态、边界、证据链接与 `tests/test_doc_claims.py` 对应声明钉，跑受影响测试而非默认全量。

## 8. 本文维护原则

资产新增、改名、退役或边界变化时先改本表再宣传能力；每条“已有”都有源码/测试/证据链接，每条“没有”都能由反例或具名拒绝复核；旧证据只说明当时能力，当前状态以实际 SHA、测试和回读为准；**复用优先于新造，agent 判断优先于自动优化，检查器负责拦住坏图而不是追求美图。**
