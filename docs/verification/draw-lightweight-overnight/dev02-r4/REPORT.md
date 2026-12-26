# DRAW-DEV02-R4 — DEV-02 参数全显 / 正地旗 / 文字分离精修报告

## 1. 结论与最佳推荐
- 最佳推荐轮次：r2（立创 test v4 / Schematic11 下新建页，图页 P14，pageUuid = 7f2b02953860f950）。
- 真机落图回执：draw plan rc=0 / ok=true，draw apply rc=0 / outcome=applied（liveMoveOk=false 为 run_host_apply.py 已知现象，不计失败）；参考页保护核对 p10ShaMatchesKnown=True。
- 本批只通过 sch.doc.new 自动在 Schematic11 下新建并写入空白页（r1=P12、r2=P14），未打开/修改/删除 Schematic2/3/4/6 参考页或已有 P1–P10 测试页；未关工程、未重开工程、未跑 Protel2/CUA、未重启立创 GUI、未拉起 lceda-pro.exe。
- 离线准入（每轮上真机前 CLI 实测）：两轮 draw plan --agent-proposal 均 exit=0、ok=true、layout.labels 为空、5 硬 kind hardViolations=0、detour-last-resort=0、提案 14/14 valueVisible=true（r2 CLI 实测 rc=0，sec=19.2s）。
- 关工程磁盘重载 + 宿主 Protel2 逐脚终验 + draw lint：按任务书约定由主代理在本代理交卷后统一串行执行，本报告不冒充已完成该终验。

## 2. 设计思路与关键实测发现
1. 严格沿用主链 agent-adjusted（draw plan --agent-proposal → draw apply），只调提案座位与 rotation/mirror/valueVisible，不改 src 引擎、不自造 builder。
2. 保留底稿 B 好骨架：J1(180,F)、U1(0,F)、U2(180,T)、L1(180,T)、J2(0,F)；J2.1 CANH 在上、J2.2 CANL 在中、J2.3 GND2 在最下配 rot=0 正立向下地旗；L1–J2 中心距 200.1（在 170–205 内）。
3. 消 CAN_TX_BUS 小凹口：底稿 B U2.y=490 时 CAN_TX_BUS 被 U2.2 侧向 GND2 旗 glyph 挡住，在 y=470 下凹 5 单位形成 4 折。把 U2 移至 (475,495) 后，r1/r2 宿主实测 CAN_TX_BUS 为单次折上（netBends=2、长 95），CAN_RX_BUS 2 折/115；6 条主信号网全部 netBends ≤ 2、长度 70–115、主信号 detour-relaxed=0、无 U 回环。
4. 宿主 Name 属性与型号串实测：宿主 geometry.json 显示 L1/D/J/U 的 Name 为 ={Manufacturer Part}，故 valueVisible=true 时 L1 印 ACT45B-510-2P-TL003（宽约 71 模型单位，从 value 锚点左端起印），而非规划器模型中窄的 51uH。据原生 PNG 蓝色像素标定墨迹框后，把 L1 左移至 (635,490)、R1 右移至 (720,475)：r1/r2 原生 PNG 上型号串与 120Ω 之间留出清晰白缝（模型框间隙 ≈18.5），消除底稿 B 的相碰。
5. TVS 支路几何约束与解法（r1 → r2 自纠）：本引擎轻量规划器 agentadjusted.py:3094 禁止异网导线交叉，且 pin-flags 模式每个电源脚各放一旗。L1(180,T) 下 CANH 下总线位于 CANL 下方，把 D2(rot=270) 硬塞进两母线之间会迫使 CANH 绕大矩形或不可达（离线实测 CANH detour-last-resort / unroutable_net）。r1 将 D2 抬高至 (665,585,rot=90) 释放顶旗文字空间，但原生 PNG 上顶地旗仍直贴 TVS 顶脚（D 顶脚针长到本体间隙 19.5 ≈ 地旗 glyph 高 19，规划器总选 d=0 直贴）。r2 改让 D2 水平横放 rot=180 于 (700,560)：pin 1 向右经短 L 线接 CANL，pin 2 向左配正立向下 rot=0 地旗，地旗与 TVS 本体/位号/SMBJ24CA 完全不碰；D1 保持 (795,430,rot=270) 下方悬挂正地旗。r2 layout.json notes 中 detour-relaxed 为 1 处（明细见注 3，ratio≤1.6，主信号 detour-relaxed=0），符合任务书 §④.4 放宽口径。

## 3. 四版对比表（读数均从各轮真机 layout.json 亲算）

注 1：value 文本数——JP1 的符号 profile 与宿主属性本身不含 value 显示行（_al_part_geom 仅返回 reference），因此 13 个非空值器件全部显示 value 文本即为全显；提案中 14 个器件 valueVisible 均显式为 true。layout.json 的 layout.parts 元素 schema 本身只含 partId/reference/symbolRef/symbolHash/x/y/rotation/mirror（不含 valueVisible 键），故 layout 侧以 layout.texts 中 13/13 非空值器件的 value 条目核验全显。
注 2：主信号折角列与长度列内部顺序均为 CAN_TX / CAN_RX / CAN_TX_BUS / CAN_RX_BUS / CANH_PHY / CANL_PHY。
注 3：detR 取自 layout.json 的 notes 中 detour-relaxed 原始条目数；r2 明细：detour-relaxed: net CANL pin J2.2 route (805.0, 495.0)->(745.0, 495.0) accepted under ratio=1.6 slack=40（r1 明细：[]）。

| 版本 | pageUuid | 提案 valueVisible=true | value 文本数 | 主信号折角 netBends | 主信号长 netLen | rawSegSum | GND 旗旋转分布 | L1–J2 中心距 | D1–D2 dx | L1 型号与 120Ω | detR / detL | hardV / labels |
|---|---|---|---|---|---|---|---|---|---|---|---|---|
| 底稿 A（P9） | c932966cc6d93627 | 12/14（L1、R1 为 false） | 11 | CAN_TX:2; CAN_RX:2; CAN_TX_BUS:2; CAN_RX_BUS:2; CANH_PHY:2; CANL_PHY:2 | 70/70/95/115/95/95 | 1250 | GND1:r0x3,r180x1; GND2:r0x6,r180x1,r270x1 | 255.0 | 160.0 | 未显示（隐藏） | 0 / 0 | 0 / 0 |
| 底稿 B（Schematic11 P10） | b676274c930e028a | 14/14 | 13 | CAN_TX:2; CAN_RX:2; CAN_TX_BUS:4; CAN_RX_BUS:2; CANH_PHY:2; CANL_PHY:2 | 70/70/100/110/105/105 | 1185 | GND1:r0x3,r180x1; GND2:r0x7,r270x1 | 190.1 | 130.0 | 重叠（间隙≈0，右尾相碰） | 0 / 0 | 0 / 0 |
| 本轮 r1（P12） | 8ca0035c70114303 | 14/14 | 13 | CAN_TX:2; CAN_RX:2; CAN_TX_BUS:2; CAN_RX_BUS:2; CANH_PHY:2; CANL_PHY:2 | 70/70/95/115/100/90 | 1230 | GND1:r0x3,r180x1; GND2:r0x7,r270x1 | 200.1 | 130.0 | 分离（模型框间隙≈18.5） | 0 / 0 | 0 / 0 |
| 本轮 r2（P14，最佳） | 7f2b02953860f950 | 14/14 | 13 | CAN_TX:2; CAN_RX:2; CAN_TX_BUS:2; CAN_RX_BUS:2; CANH_PHY:2; CANL_PHY:2 | 70/70/95/115/100/90 | 1190 | GND1:r0x3,r180x1; GND2:r0x7,r270x1 | 200.1 | 95.0 | 分离（模型框间隙≈18.5） | 1 / 0 | 0 / 0 |

### 补充指标
- TERM_MID 长度：r1=10.0，r2=10.0（均 ≤25）。
- r2 全部线长 netLen：{"5V_CAN": 15.0, "GND1": 20.0, "GND2": 50.0, "CAN_RX": 70.0, "CAN_TX": 70.0, "CANL_PHY": 90.0, "CAN_TX_BUS": 95.0, "CANH_PHY": 100.0, "CAN_RX_BUS": 115.0, "CANH": 230.0, "CANL": 275.0, "TERM_MID": 10.0, "STB_S": 50.0}。

## 4. 逐轮原生 PNG 亲眼核对记录（本责任代理亲看）
- 底稿 A（P9 native.png）：U1→U2 与 R1–JP1 清爽，但 L1/R1 藏值，J2 倒挂使 GND2 地旗在顶部倒置。
- 底稿 B（P10 native.png）：120Ω 显示、J2 正地旗；但 ACT45B-510-2P-TL003 右尾与 120Ω 相碰，D33 顶部地旗叠顶，CAN_TX_BUS 有 5 单位小凹口。
- 本轮 r1（P12，pageUuid=8ca0035c70114303，drawApply.rc=0 outcome=applied）：ACT... 与 120Ω 分开，CAN_TX_BUS 消成单次折（2 折/95）；但 D36（D2）仍在上方且顶地旗直贴 TVS 顶脚（无引线间隔），TVS 支路观感未达最佳。
- 本轮 r2（P14，pageUuid=7f2b02953860f950，drawApply.rc=0 outcome=applied）：D39（D2）横放在 L14 右上方空白区，右 pin 1 短 L 接 CANL，左 pin 2 配正立向下 GND2 地旗，D39 在上、SMBJ24CA 在下，互不挤压；D38（D1）下方挂正地旗；ACT... 与 120Ω 白缝清晰；6 主信号短直 ≤2 折；rawSegSum=1190（仅比底稿 B 的 1185 多 5，≤1300）。

## 5. 产物与路径索引
- worktree 证据目录（已提交跟踪）：docs/verification/draw-lightweight-overnight/dev02-r4/
  - 各轮提案：proposal_r1.json、proposal_r2.json
  - 最佳轮（r2）：best_plan.json、best_layout.json、best_native.png、best_receipt.json
  - 对照轮（r1）：r1_layout.json、r1_native.png、r1_receipt.json
- 主仓外本地原始产物目录（行内代码路径）：
  - r1 目录：E:/boardwise/.tmp_a_side/lightweight_overnight/dev02_r4/r1/
  - r2 目录：E:/boardwise/.tmp_a_side/lightweight_overnight/dev02_r4/r2/（含 phase1_receipt.json、plan.json、layout.json、plan_summary.json、apply_result.json、apply_render.png、host_metrics.json、crop_left.png、crop_right.png）
  - 草稿脚本与离线中间产物：E:/boardwise/.tmp_a_side/lightweight_overnight/dev02_r4/work/

## 6. 残余瑕疵（如实披露）
1. J2（P14 J28）pin 2 (CANL) 左侧仍有小段矩形回勾：因 L1(180,T) 的 CANL 在上而 J2(0,F) 的 J2.2 CANL 在中，非交叉布线器为保持 CANL 不跨 CANH 从右侧绕行接入（紧凑、无大回环，逐脚连通待主代理重载 Protel2 终验）。
2. ACT45B-510-2P-TL003 尾端 003 下方紧邻 CANH 分支短横线与连接红点（字本身可读且与 120Ω 已分开；规划器只预留 51uH 窄框所致）。
3. U2（P14 U53）左侧 5V_CAN 横旗的竖排蓝色文字与其绿色横引线局部相交（与底稿 B 同因，侧向旗 label 框未入规划器文字框表）；图面整体可辨。
4. 本轮未做关工程磁盘重载、Protel2 逐脚对拍与 draw lint，待主代理按红线统一串行执行验收。
