# 717K 计划书：R/C 关系约束、文字预约与分载体标签的可证伪验证

> 状态：**K6B HOST_OUT 单项离线视觉通过；整页仍未验收，K6C native-off-carrier 待做**。本文件是后续小批派单的唯一试验基线；不把计划探针写成正式验收，不修改 717J 的历史预注册原文。
>
> 基线：HEAD `60e2276da096f942b0f9ff71919ce5f0c52eb73c`；混合未提交树。`drawcompiler.py` SHA-256 `047CDFCD78CA6D241D21218BEE84729DE966948E8C9D8317DF8B2FED8A2A00FE`，`textmetrics.py` SHA-256 `B35C219D352525B92A90E0CAD3638FD8716970E4AFC5269471AF3F82487F1BA3`。

## 1. 目标与裁决

目标不是照竞品图片调图，而是验证以下机制能否在未见输入上复用：

1. 声明关系决定表达，候选仍走确定性首次适配与成功登记；
2. 标签/旗标/文字在实际构建前预约，失败能指出对象与原因；
3. 文字包络随字形而非字符数变化；
4. 三成员局部网的每条不连续导体都有可见同名去向；
5. 需要局部回退时复用同一 `_build_candidate`、独立门禁、逐脚和排序，不出现第二套布局器。

**证据优先，缺口才改。** 计划探针已经表明现有 `serviceLayout` 能满足三载体可见性，因此不预设必须新增生产代码。若正式回归和独立视觉均通过，本批交付可以是“现有机制经未见输入验证”，不能为了有补丁而制造补丁。

非目标：图片相似度、MCU 坐标继续调参、任意拓扑一键成图、原生写入/保存回读、真机、安规、全量测试、发布或对外交付。

## 2. 研究后必须修正的预注册

原始文件：[717J NEXT-EXPERIMENT](../evidence/717j_draw/NEXT-EXPERIMENT.md)。保留原文，以下为本批修订。

### 2.1 原四件拓扑不能承担全部试验

探针使用 R1/R2/C1/C2：VIN=`R1.1 C2.1`，OUT=`R1.2 R2.1 C1.1`，GND=`R2.2 C1.2 C2.2`。

- `rc-lowpass` 的 T0/T1 在标准页框均有 6 个候选，但首选几何相同；没有合法的一脚标签或两脚直线见证使 `stubLaneReserve` 的因果可辨。
- `rc-lowpass` 自身对 OUT 发出 `direct-wire` 义务，和 `localLabelObligations` 在编译前互斥；这不是布局算法失败。
- 空 `grammarRef` 被具名拒绝；`mixed-island` 对全两脚件且无核心的组合也不能承接该串联关系。声明 `freeParts` 又会破坏无核心支路银行的整组完整条件。
- 因此原四件拓扑只保留为**合同反例和 T1 合法无操作对照**，不得强行改成支持 T3 的文法或删除 direct-wire guard。

### 2.2 主试验采用公开修订的宿主拓扑

在原 R/C 关系上增加三脚接口宿主 J1，并增加一个单脚开放接口 HOST_OUT：

| 网 | 成员 | 作用 |
|---|---|---|
| VIN | R1.1、C2.1、J1.3 | 原并联输入关系 + 宿主供电脚 |
| OUT | R1.2、R2.1、C1.1 | **仍恰好三成员**，检验局部多载体标签 |
| GND | R2.2、C1.2、C2.2、J1.1 | 原泄放/延时回流 + 宿主地 |
| HOST_OUT | J1.2 | 单脚 signal，给 `stubLaneReserve` 提供合法作用对象 |

J1 只提供合法的 `mixed-island` 核心与开放接口，不反改 R/C 功能归属。功能说明仍是“VIN 分压/RC 延时与泄放”；不得看输出图后改 module/island。

所有主试验臂统一：

- `grammarRef="mixed-island"`，`modules[rc].core="J1"`；
- `textPlacement="native-attr"`；
- `serviceLayout={"pinGap":30}`，复用 `_native_label_visibility(..., separate_runs=True)` 的既有分载体可见合同；
- **不声明 OUT 的 `portRoles` 侧向**。探针证明“OUT=output/right + serviceLayout”会与标签座位规则冲突；去掉的是这条冲突的表达侧向，不是电气事实、guard 或文字；
- 不写坐标锁、不改页框、不改 `flag_lead_limit`、不隐藏文字。

`serviceLayout={}` 不是合法输入，`pinGap` 必须为正有限数；正式输入固定 30，不再扫描该值。

### 2.3 T0–T3 是三个独立比较组，不是串行继承

| 比较组 | 文件 | 相对同组基线唯一变化 | 主要证明 / 不能证明 |
|---|---|---|---|
| 预约 | T0、T1 | 仅 `labelPolicy.stubLaneReserve` false→true | 证明单脚标签的预约顺序与成功登记；**最终几何相同不等于未生效** |
| 字宽 | T2a、T2b | 仅 OUT 名 `iiiiii`→`隔离反馈节点`，二者均带 OUT 本地标签义务 | 证明包络随字形变化；**不单独证明宿主中文墨迹完全吻合** |
| 表达 | T0、T3 | 仅增加 OUT `localLabelObligations` | 证明三成员表达与分载体可见；其它件可合法让位，不要求其它网几何冻结 |

共 3 份 CircuitSpec（OUT、iiiiii、隔离反馈节点）和 5 份 PresentationSpec（T0/T1/T2a/T2b/T3）。每份原始输入独立落盘并记 SHA-256；禁止把内存派生冒充原声明。

## 3. 已核实的生产接入点

| 事实 | 位置 | 计划含义 |
|---|---|---|
| `stubLaneReserve` 缺省关闭；开启影响单脚标签顺序和待走直线预约 | `drawcompiler.py:_stub_lane_reserved` 19905；`_start_lead_lanes` 28963–28966；`_lead_lane_reservations` 29120–29124 | T1 以调用顺序、预约格和拒因为证据，不要求几何必然变化 |
| 本地标签盒在旗位前预约 | `_reserve_local_label_box` 29990；调用 29970 | 用预约审计和变异检验，不能只看最终 label 数 |
| 文字盒使用编译器 `text_width` / `font_text_box` | 589–614；`_label_at` 19989；`_local_label_trial_box` 31590 | 当前 `iiiiii`=21、中文六字=48，适合判伪字符计数；不是独立宿主墨迹测量 |
| 另有宿主渲染 Arial 尺 | `core/textmetrics.py:advance/render_width` 160–226 | 同一对名字约为 9.5216 与 47.1791；作为独立参照，不与编译器盒强行等值 |
| 每模块一名与每载体一名是两种既有路径 | `_native_label_visibility` 18658；`separate_runs` 18813–18828；调用 26375–26378 | 主试验统一 `serviceLayout`，OUT 必须 3×`native`、0×`native-hidden` |
| 候选统一走构建、独立门禁和排序 | `_build_candidate` 24266；`_build_one_variant` 25349；`_record_built_candidate` 20966；`rank_key` 31864 | 新证据不引入第二 LayoutPlan、router、gate 或评分器 |

### 计划探针读数（不是正式验收）

证据：[planning_probe.py](../evidence/717k_draw/planning_probe.py)、[planning-baseline.json](../evidence/717k_draw/planning-baseline.json)。

- 最终主拓扑 T0/T1：各 2 候选，首个计划的器件原点、标签、旗和线相同；说明必须审计预约过程。
- T3/T2a/T2b：各 3 候选，OUT 均为 3×`native`、0×`native-hidden`，器件原点相同；字宽差异体现在包络/导体，不把候选数或原点变化当验收条件。
- 未统一 `serviceLayout` 时，OUT 为 1×`native` + 2×`native-hidden`，证伪“有三个 LayoutLabel 就有三个可见去向”。
- 全部上述成功臂保存的 hard/grammar 均为空；尚未完成正式逐脚负控、碰撞全账、P44、独立视觉或原生核验。

探针 SHA-256：脚本 `9092F34A48AA50C43E5EE98967E26A59A74F75AE4A7A6223CEBF6208FCBB73E6`；结果 `9624A2063B653027967FCC30DB1ACCA4B16309FCC592FB7521072DE70A6F371D`。

## 4. 串行实施批次

每批只一个缺口、一个文件域、一个完成条件。子代理最多 40 步/30 分钟，主代理按批验收；任一停止线触发即交“停止/未验收”。

### K1 — 冻结输入与独立证据尺（先不写生产）

**文件域**：新建 `tests/test_717k_rc_mechanism_experiment.py` 与 `evidence/717k_draw/` 本批输入、脚本、结果；不改 fixtures、不改生产。

1. 落盘 3 份 CircuitSpec、5 份 PresentationSpec、1 份离线 profile book；逐文件 SHA-256。profile 明确标为合成/既有离线几何，**没有校准文字锚和原生身份保证**。
2. 用生产 `compile` 生成候选；另用生产 `readability.check` 注入 `check_grammar`，分别保存 saved findings 与独立 checker 结果。
3. 独立 `derive_netlist` 对 11 个声明脚逐脚核对：VIN 3、OUT 3、GND 4、HOST_OUT 1；无多脚、漏脚、错网。
4. 逐脚负控：删一条 OUT 载体、把 C2.2 错并入 OUT、源网表换一脚，旧期望都必须红。
5. 建立碰撞账：本体、pin 通道、旗/标签、编译器文字盒两两检查，打印对象、盒、预约原因；不能打印“无冲突”而不列测量范围。
6. 固定 T0/T1/T2a/T2b/T3 基线与原始拒绝，不追参。

**完成条件**：证据尺自身负控有效；若主臂合同/拓扑/profile 不成立，停在 K1，不进入生产修复。

**K1 实测**：五臂均有候选，全部候选 saved/independent hard/grammar 为空，11 脚逐脚回验通过；三类网表负控与人工重叠负控均拒绝。主代理 focused **9 passed**，脚账/碰撞两项证据尺变异各 **1 failed, 8 passed**，恢复后各 **1 passed** 且 SHA 一致。生产未改，K2–K5 未做。见 [K1 主验收](../evidence/717k_draw/K1-MAIN-REVIEW.md)。

### K2 — 预约因果与审计（默认复用，不为改而改）

**决定行**：`_lead_lane_reservations` 29120–29124 的单脚标签 `local_first`；`_reserve_local_label_box` 29990。

1. 在测试中围绕现有 `_reserve_label_stubs`、旗位登记和 `_take_lane` 做窄 spy，记录 T0/T1 的调用顺序、格集合所有者和最终拒绝理由。
2. T1 合格条件：开关被读取、HOST_OUT 在旗/宿主支路前完成预约、最终载体与预约一致。T0/T1 几何相同可以是合法结果，不能据此判无效。
3. 若现有输出无法给出来源，只允许一个**审计小批**：首选在 `_take_lane` 成功点按既有 kind/net/member 记录固定前缀，并在 `plan_notes` 汇总处（当前约 26406）写入既有 notes；失败仍写 RejectedCandidate。预测只增审计、几何不变。不得新建并行账本、改 `_lead_lane_reservations` 返回签名或改几何凑差异；只补失败 reason 不够，因为成功 T0/T1 仍不可辨。
4. M1：在隔离副本令 `_stub_lane_reserved` 恒假或移除单脚 `local_first`，预约顺序/格集合断言必须先红；恢复 SHA 后转绿。

**预测**：T1 最终几何可不变，但预约轨迹不同；若轨迹也完全相同，才判本案未生效。

**K2 实测**：T1 的实际先序预约来自 `_pre_group_label_lanes`；主 `_lead_lane_reservations` 因 `reserved_labels` 跳过 HOST_OUT。隔离 pre-group 后，29120–29124 的 `local_first` 也独立生效。T0 在本夹具中同样先于旗/宿主支路，不能把顺序本身当两臂差异。主代理 focused **15 passed**；开关失效 **5 failed, 10 passed**，删除 `local_first` **4 failed, 11 passed**，恢复分别 **5/4 passed** 且 SHA 一致。T0/T1 的几何对象相同，hash 差异只来自输入来源/provenance。生产未改，K3–K5 未做。见 [K2 主验收](../evidence/717k_draw/K2-MAIN-REVIEW.md)。

### K3 — 文字包络与字宽对照（区分两套尺）

**决定行**：`text_width` 589–601；`font_text_box` 604–614；`_local_label_trial_box` 31590–31640。

1. 断言 T2a/T2b 除 OUT 名字及其派生摘要外声明等价，成员逐字相同，码点数均为 6。
2. 断言编译器宽度 21≠48，三个 OUT 标签盒宽随同一尺变化；盒、导体和相邻对象无冲突。
3. 用 `textmetrics.render_width` 独立记录约 9.5216/47.1791，核查编译器保守盒是否覆盖该估计；不把两套尺相等写成条件。
4. 中文宿主真实墨迹仍未验。若独立离线渲染显示压线，先区分预览字体回退、盒模型和预约漏账，不能直接调阈值。
5. M2：把 `text_width` 变异为只按字符数计宽，T2 的宽度与盒断言必须先红；恢复 SHA 后转绿。

**预测**：器件原点不变也合法；字宽证据在标签盒与相应载体，不在“图看起来变化大”。

**K3 实测**：T2a/T2b 共 6 个候选、18 个 OUT 标签盒，宽度全部与 live `text_width`/`font_text_box` 一致（21/48），并保守覆盖独立 Arial 参照（约 9.5216/47.1791）。主代理 focused **21 passed**；字符计宽变异 **6 failed, 15 passed**，固定盒宽 **7 failed, 14 passed**，恢复分别 **6/7 passed** 且 SHA 一致。结论只到编译器 LayoutPlan 层，中文宿主墨迹、视觉和原生未验，K4–K5 未做。见 [K3 主验收](../evidence/717k_draw/K3-MAIN-REVIEW.md)。

### K4 — 三成员 OUT 的表达与可见去向

**决定行**：`_native_label_visibility` 的 `separate_runs` 分支 18813–18828。

1. T0 与 T3 只差 OUT `localLabelObligations`；VIN/GND/HOST_OUT 的电气成员与旗/标签政策不变。
2. T3 每条不连续 OUT 导体组件恰好一个可见同名标签，合计 3×`native`、0×`native-hidden`；label 必须落在自己载体上，不能只数对象。
3. `_reserve_local_label_box` 的预约记录与最终盒一致；其它件若让位，必须有拒因/预约原因，不要求其它网 origin 冻结。
4. M3：令 `separate_runs=False` 或恢复“每模块只显示一名”，可见性断言必须出现 1 visible + 2 hidden 而变红；恢复 SHA 后转绿。
5. M4：令 `_reserve_local_label_box` 返回空集，预约格/座位/碰撞断言必须先红；只有实际调用被观测时才记覆盖。

**K4 实测**：T0 为 1 个连续 OUT 组件、无标签；T3 每候选为 3 个单脚组件，各 1 个 `native` 同名标签、0 个 hidden。9/9 最终标签均找到同构建同 net/partId、`far==anchor` 且 `cellCount>0` 的预约；9/9 试框与最终 bbox 不同，只记录不冒充逐点一致。主代理 focused **28 passed**；separate-runs/预约格两类生产变异均 **7 failed, 21 passed**，恢复均 **7 passed** 且 SHA 一致。生产未改，K5、视觉、原生未做。见 [K4 主验收](../evidence/717k_draw/K4-MAIN-REVIEW.md)。

### K5 — 局部回退、P44、视觉与文档闭环

1. 先查各臂是否实际发生 `_try_local_seat_retry` 或 `LabelFallback`。未发生就明确写“本拓扑未覆盖局部回退”，不得靠变异一个未走到的函数冒充验证。
2. 若发生，M5 令 `_local_seat_retry_targets` 为空，对应重试记录与候选断言先红；若未发生，另派一个由真实拒因驱动的最小见证，不在本批调参制造拒因。
3. 打印 P44：
   - P1：件/线/标签/旗数量与各功能件到宿主脚距离，距离只诊断；
   - P2：各网旗标、旗域成员与同形关系，不用旗数证明归属；
   - P3：每段 `path=Σ子边曼哈顿长`、`direct=端点曼哈顿距`、`excess=path-direct`，打印最大项与必要绕行理由；
   - P4：器件原点 `[maxX-minX,maxY-minY]` 两维跨度，不设通用阈值。
4. 独立视觉只看原始三文件、最终 plan、渲染与复算命令，不看竞品图或实现者推理。逐岛回答功能、R1/C2 与 R2/C1 关系、三网连接、文字/旗标、折线、S-22 和每个 OUT 去向。
5. 原生 profile 文字锚未校准、原生编辑器写回/保存回读未做，必须单列；机器 ok 不替代视觉。
6. 同步 `draw-agent-assets.md`、draw-line、TASKMAP、SCHEDULE、handoff 和声明钉；只写实际覆盖。

**K5 实测与判废**：局部座位/表达回退均为 0 调用，记 not-triggered，不做 M5。13 个候选的 P44 全部独立重算，主代理 focused **33 passed**，五臂诊断渲染与负控完成。独立盲读却判五臂全部 FAIL：HOST_OUT 无可见载体、J1.1 与其余 GND 旗反向、R2/C1 地端不一致；T0/T1 另有无 OUT 名与 S-22 脚尖急折，T2a/T2b 小蓝标无法可靠辨认。拓扑旧文案也已勘误：R1 串联 VIN→OUT，C2 是 VIN→GND 输入旁路，R2/C1 才是 OUT→GND 并联。停止调参，下一步只侦察 HOST_OUT 的离线可见载体，其余拒因分批处理。见 [K5 主审](../evidence/717k_draw/K5-MAIN-REVIEW.md)、[独立盲读](../evidence/717k_draw/blind-visual.md) 与 [拓扑勘误](../evidence/717k_draw/ERRATUM-K5-TOPOLOGY.md)。

**K6A 侦察结论**：T0 的真实 `module_plan` 已生成 HOST_OUT `(355,715)→(365,715)` 的 10 单位交付短桩，网名沿短桩打印；当前 `svgpreview` 只画 LayoutPlan segments，并在无 carrier 时画静态预约盒，因而制造脱线预览。推荐只给 `render_svg` 增加可选 `delivery_wires`，消费真实 PlanDrawWire 和现有 name-row 尺，默认空保持旧输出；不改 LayoutPlan/drawcompiler/drawapply。T3 的 `module_plan` 另因两处 OUT 名字离载体具名拒绝，不能借此宣称整页通过。详见 [K6A 侦察](../evidence/717k_draw/K6-HOST-OUT-RECON.md)。

**K6B 实测**：`render_svg` 已可选消费真实 `delivery_wires`，缺省输出与 K5 逐字节一致；T0/T1 的 10 条交付线去重后仅投影 HOST_OUT 一条，实际为 `(355,715)→(365,715)`，name-row 从 `(360,715)` 起。主 focused **126 passed**；丢线变异 **6 failed, 120 passed**，忽略 name-row **4 failed, 119 passed, 3 errors**，恢复分别 **6/7 passed** 且 SHA 一致。局部独立视觉两臂 HOST_OUT 均 PASS，脚号 2 拥挤但不挡连接。只关闭 HOST_OUT 单项，T3 native-off-carrier、GND、支路、S-22 和小蓝标问题仍未关闭。见 [K6B 主审](../evidence/717k_draw/K6B-MAIN-REVIEW.md)。

## 5. 文件域与隔离

| 批次 | 允许修改 | 禁止 |
|---|---|---|
| K1 | 新测试、evidence/717k_draw 新输入与脚本 | 生产、既有 fixtures、其它线文件 |
| K2 | 若确需审计：`drawcompiler.py` 一个审计 hunk、同一新测试、717K evidence | LayoutPlan 新模型、第二预约账本、几何调参 |
| K3/K4 | 只有证实缺口时才给 `drawcompiler.py` 对应单一函数域、同一新测试、717K evidence | `textmetrics.py` shared 改动、删 guard、隐藏文字、手写 LayoutPlan |
| K5 | 独立视觉/证据与任务文档 | 实现者自签、原生/真机声明、全量声明 |

若确需 shared parser/model/CLI/textmetrics 改动，立即停止本算法批，另走 `tasks/shared-platform.md` 集成锁。CLI 不变则不扩 DSH 工具面。

## 6. 变异、恢复与测试纪律

- 修改前备份本批文件到 `.tmp_717k_draw/backup/`；生产变异用 Copy-Item/cp，至少两类独立因果变异，恢复后 SHA-256 逐字一致；禁 git restore/checkout。
- M1 预约、M2 字宽、M3 分载体可见是核心三项；M4 标签盒预约和 M5 局部回退只在实际路径被观测后计入覆盖。
- 不用删断言、skip/xfail、扩大页框、改 `flag_lead_limit`、隐藏文字或手写 LayoutPlan 取得绿灯。
- 计划阶段只跑文档聚焦；实现阶段按影响面选择 L1/L2，L3/full 必须另获明确授权。真机、bridge/daemon、git 写、移动/删除均另授权，删除只能走回收站。

建议命令（按当批实际文件替换）：

```powershell
& .venv/Scripts/python.exe -B -X utf8 tools/release_check.py focused tests/test_717k_rc_mechanism_experiment.py *> evidence/717k_draw/focused.log
& .venv/Scripts/python.exe -B -X utf8 tools/release_check.py focused tests/test_doc_claims.py *> evidence/717k_draw/doc-claims.log
```

修改 `drawcompiler.py` 后还须按 `docs/handoff.md` 重录引擎证据并跑对应 provenance 聚焦，不得只跑新测试。

## 7. 总停止线

任一情况出现即停止并交真实红项：

1. 需要改网表、反改功能岛、删 direct-wire/local-label 冲突检查或伪造宿主 profile 才能继续；
2. 任一主臂硬冲突、grammar finding、逐脚不等价、摘要不符或可见去向缺失；
3. T1 连预约轨迹也不变却宣称生效，或仅用几何变化代替预约证据；
4. T2 仍按字符数等宽、真实渲染压字，或把编译器保守盒冒充宿主实测；
5. T3 依赖同网双义务、隐藏多余标签、只看 label 对象数；
6. 局部回退未触发却宣称已覆盖；
7. 连续两轮同一拒因无新证据，或需要扩页、调阈值、换样本/参数挑图；
8. 缺 P44 任一项、逐脚负控、独立视觉或应做的生产变异。

## 8. 实施前确认点

推荐按本文件的**宿主修订拓扑 + 统一 serviceLayout + 证据优先**直接实施。若坚持原四件 R/C 不可增加 J1/HOST_OUT，则只能做 T0/T1 合法无操作和合同拒绝，不能完成三成员标签与字宽主试验；应重新缩小目标，而不是改生产合同迎合样本。

最终每批报告必须分列：生产 compile/readability、逐脚连通、独立视觉、P44、变异红绿、原生未做项、实际测试命令与汇总行。计划探针不算其中任何一关的正式通过。
