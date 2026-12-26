# DRAW-DEV02-R2 — DEV-02 责任绘图代理在 LW4 减重引擎上的紧凑重画与看图自纠报告

## 1. 结论与最佳推荐

- **推荐最佳轮**：`r2`（真机图页 `P9`）
- **最佳推荐 pageUuid**：`c932966cc6d93627`（`r1` 对照页 `pageUuid`：`6e59b06dc6567350`，图页 `P8`；两轮均位于 V4 `test v4`（`projectUuid=1ea6af15c2b1bd8132b46a0648d4e149ced21066c4a6650bbffd40dc5e286a5b`）`Schematic11` 下由 `sch.doc.new` 新建的空白页，旧页与参考页未动）
- **主仓本地最佳轮产物路径**（行内代码路径，供主代理重载终验定位）：
  - 提案：`E:/boardwise/.tmp_a_side/lightweight_overnight/dev02_r2/work/proposal_r2_final.json`
  - 真机 plan.json：`E:/boardwise/.tmp_a_side/lightweight_overnight/dev02_r2/r2/plan.json`
  - 真机 layout.json：`E:/boardwise/.tmp_a_side/lightweight_overnight/dev02_r2/r2/layout.json`
  - 真机 phase1_receipt.json：`E:/boardwise/.tmp_a_side/lightweight_overnight/dev02_r2/r2/phase1_receipt.json`
  - 原生渲染 PNG：`E:/boardwise/.tmp_a_side/lightweight_overnight/dev02_r2/r2/apply_render.png`
- **状态边界**：本报告仅证明 Phase 1 真机落图（`draw plan` + `draw apply`）成功及落图后即时原生渲染肉眼自审结果；按任务书纪律，**保存→关工程双 null→磁盘重载→重载后 Protel2 逐脚对拍与重载后原生 PNG 终验由主代理统一执行**。本代理未做任何关工程/重开/CUA/Protel2 导出操作，故重载后连通终验状态记为**待主代理终验**。
- 参考页保护：两轮前后 `Schematic2/3/4/6` 全部 `.esch2` 文件 SHA-256 与任务前快照逐字节一致（mismatch 为空、无新增 `.esch2`）。`run_host_apply.py` 末尾 `liveMoveOk=false` 为已知现象（`edit plan --move` 拒绝旗附着线），两轮 `phase1_receipt.json` 均 `ok=true`、`drawPlan.ok=true`、`drawApply.outcome=applied`。

## 2. 电路拓扑理解与座位设计思路

电气事实严格来自 `circuit.json`（14 个器件、14 个网络、`nc=[]`；`U2.5 Vref` 不属于任何网络，保持不接线）：
- 逻辑侧：`J1.1—U1.3 (CAN_TX)`、`J1.2—U1.2 (CAN_RX)`、`U1.1/C1.1/C2.1 (3V3)`、`J1.3/U1.4/C1.2/C2.2 (GND1)`。
- 总线侧：`CAN_TX_BUS = U1.6—U2.1(TXD)`、`CAN_RX_BUS = U1.7—U2.4(RXD)`；`5V_CAN = U1.8/U2.3/C3.1/C4.1`、`GND2 = U1.5/U2.2/J2.3/C3.2/C4.2/R2.2/D1.2/D2.2`；`STB_S = U2.8—R2.1`（`R2.2` 接 `GND2`）；`CANH_PHY = U2.7—L1.1`、`CANL_PHY = U2.6—L1.2`；`CANH = L1.4/R1.1/D1.1/J2.1`、`CANL = L1.3/JP1.2/D2.1/J2.2`、`TERM_MID = R1.2/JP1.1`。

关键座位决策（全部坐标 5 栅格，模型坐标 +y 向屏幕上方）：

1. **U2 姿态与走廊净空**：选 `U2` 为 `rot=180, mirror=true`，`U1` 为 `rot=0, mirror=false`。`U1` 右排 `U1.7 (INA/CAN_RX_BUS)` 在上（y+5）、`U1.6 (OUTB/CAN_TX_BUS)` 在下（y-5）；`U2` 左排从上到下为 `RXD(4, +15)`、`VCC(3, +5)`、`GND(2, -5)`、`TXD(1, -15)`。两者 RX 在上、TX 在下顺序天然一致不交叉。取 `U1.y=480`、`U2.y=495`（`r2` 中 `U2.x=475`）使 `TXD` 位于 y=480、`U1.6` 位于 y=475，入廊折角小。另测过 `U2` `0/false`（走廊单次交叉）：虽 `CAN_RX_BUS` 可达 2 弯，但 `VCC/GND` 旗横插走廊令 `CAN_TX_BUS` 出现 7–8 弯碎折，且 PHY 侧顺序配合不如 `180/true` 干净，故弃用。
2. **去耦避走廊又贴电源**：`C3/C4` 放在 **U2 下方外侧**（约 (410,420)/(485,420)，`rot=270`：5V_CAN 脚在上朝向 U2、GND2 脚在下接地旗朝下），**彻底不放进 U1 右排到 U2 左排的走廊**，也不再占用走廊电源旗位。电容最近脚到 `U2.3` 尖端距离 r2 为 67.1 / 75.0（中心到 VCC 尖端 85.4 / 91.8）。`C1/C2` 放在 U1 上方外侧；r1 用 `rot=90` 亲眼见 3V3 箭头朝下、地旗在最上方，r2 自纠为 **`rot=270`**，亲眼确认 3V3 电源旗在正上方朝上、GND1 地旗在正下方朝下，两电容中心距 75、文字互不重叠。
3. **railMode 对比与选择**：离线对比了 `pin-flags` 与 `cluster-flags`（`railClusterRadius=45/55/60/70/80`）。在电容避开走廊的前提下，各电源脚间曼哈顿距离多大于聚簇半径，故 `cluster-flags` 要么退化为与 `pin-flags` 完全相同（仍 19 旗），要么半径调大引发跨脚铜线后 `unroutable_net` 拒图；强行增大半径把 `U1.8` 与 `U2.3` 跨走廊聚簇会拉铜线横贯走廊诱发绕行。因此两轮上真机均选 **`pin-flags`**（每脚一旗，靠 LW4 三遍旗位挑选避免旗名互叠）。
4. **右侧 L1/J2、端接与 TVS**：
   - `L1` 取 `rot=180, mirror=true`：左 `L1.2 CANL_PHY` 在上对 `U2.6 CANL`、`L1.1 CANH_PHY` 在下对 `U2.7 CANH`（PHY 无交叉），右 `L1.3 CANL` 在上、`L1.4 CANH` 在下。`J2` 取 `rot=180, mirror=true`（`J2.3 GND2` 在最上就近接地旗、`J2.2 CANL` 在中接上总线、`J2.1 CANH` 在下接下总线），主干短直连端子。
   - `R2`（STB_S 10k 下拉）竖放 `U2.8` 右下外侧（`rot=270`，`R2.1` 在上朝向 U2.8），`STB_S` 仅 50–55 单位 1 弯（r2 为 50），`R2.2` 地旗朝下短接。
   - `R1`（`rot=0`）在左、`JP1`（`rot=180, mirror=true`，`JP1.1` 左下、`JP1.2` 左上）在右，中心距 50.2（在 35–65 内），`R1.2` 与 `JP1.1` 水平对向共线，**TERM_MID 实测 15 单位、1 根水平直线、0 折角**。
   - `D1`（CANH TVS，`rot=270`）放 CANH 下方外侧 pin1 短接向上，`D2`（CANL TVS，`rot=90`）放 CANL 上方外侧 pin1 短接向下，均不跨对侧总线；两 TVS 横向中心距 160（≥90 达标），GND2 旗就近落位。
   - 为消除固有文字框压线与座位挪动，提案设 `L1.valueVisible=false`（隐藏 `51uH`：其固有框紧贴右下脚排导致 r1 早期版本穿字）与 `R1.valueVisible=false`（隐藏 `120Ω`：向右延伸约 63 单位的固有框与相邻 JP1 冲突，设 false 后两轮 moved=0、tw=0）。**所有位号（reference）均保留可见**。

## 3. 每轮离线 + 真机读数与亲眼 PNG 自审

两轮真机写均包在 `tools/swarm_task.py lock-run --name bridge-real` 全局锁内，经 `run_host_apply.py` 在 `test v4` 新建空白页落图；上真机前均先过离线生产 CLI（exit=0、ok=true、detour-relaxed=0、labels=0、hardViolations 为空、TX/RX 长 ≤175 且折角 ≤2）。

| 指标 | 上轮 lw_r1（反面教材） | 本轮 r1（P8） | 本轮 r2（P9，推荐） |
| --- | --- | --- | --- |
| 真机 pageUuid | ae7ceecca1a03fa4 | 6e59b06dc6567350 | c932966cc6d93627 |
| 离线 CLI exit / ok / detour-relaxed | 0 / True / 2 | 0 / True / 0 | 0 / True / 0 |
| 真机 draw plan rc / ok / outcome | — | 0 / True / planned (8.6s) | 0 / True / planned (8.7s) |
| 真机 draw apply rc / outcome / guardsProblems | — | 0 / applied / [] (39.2s) | 0 / applied / [] (39.5s) |
| 离线/真机 segments 条数一致 | — | 47 = 47（LW4 生效） | 47 = 47（LW4 生效） |
| detour-relaxed 数（离线/真机） | 2 / 2 | 0 / 0 | 0 / 0 |
| 总线长 rawSegSum / 真机 wire_length | — / 1525 | 1255 / 1255 | 1250 / 1250 |
| CAN_TX_BUS 路径长 / 折角（真机） | 大 U 绕 y=440 | 90.0 / 2 弯 | 95.0 / 2 弯 |
| CAN_RX_BUS 路径长 / 折角（真机） | 下潜大 U | 110.0 / 2 弯 | 115.0 / 2 弯 |
| TERM_MID 路径长 / 折角（真机） | 绕行 | 15.0 / 0 弯 | 15.0 / 0 弯 |
| STB_S 路径长 / 折角（真机） | 来回叠走 3 段 | 55.0 / 1 弯 | 50.0 / 1 弯 |
| CANH_PHY / CANL_PHY 铜线段长和 | — | 100 / 100 | 95 / 95 |
| layout.labels 数 / hardViolations 数 | 0 / 0 | 0 / 0 | 0 / 0 |
| 导线穿字 text-on-wire 数 | 多条（lint 6 ERROR） | 0 | 0 |
| 引擎挪动座位 moved 数 | 2（C2、U2） | 0 | 0 |
| U1–U2 / U2–L1 / L1–J2 中心距 | — | 170.7 / 165.0 / 255.0 | 175.6 / 160.0 / 255.0 |
| C1 / C2 最近脚到 U1.1 尖端距离 | — | 44.7 / 68.0 | 53.9 / 74.3 |
| C3 / C4 最近脚到 U2.3 尖端距离 | 堵走廊正中 | 65.0 / 78.1 | 67.1 / 75.0 |
| 旗总数（pin-flags） | 多旗叠字 | 19 | 19 |

亲眼 PNG 五条自审笔记：

- **r1（P8）**：① 两个大 U 回环完全消失，走廊 TX/RX 短直；② C3/C4 在 U2 下方外侧不堵走廊；③ 0 导线穿字、无 5V_CAN 旗名叠团（lw_r1 的 6 条 lint ERROR 形态消失）；④ R1–JP1 靠近、TERM_MID 15 直线，但支路左侧铜线分支有两个窄平行段；⑤ 整体紧凑。**主要缺点**：C1/C2 的 3V3 箭头朝下、地旗在最上方，电源地方向不合惯例。
- **r2（P9）**：① 无大 U 回环；② C1/C2 的 3V3 旗改为正上方朝上、GND1 地旗正下方朝下，方向规范且文字清晰；C3/C4 干净贴在 U2 下方外侧；③ 0 导线穿字、无旗名叠团；④ TERM_MID 保持 15 直线，STB_S 进一步缩到 50，TVS 不跨对侧总线；⑤ 紧凑度与 r1 相当且总线长更短（1250 vs 1255）。综合判定 **r2 优于 r1，选为推荐最佳稿**。

## 4. 剩余视觉瑕疵与下一步建议

1. **U2 左排电源脚处局部偏密**：VCC(3)/GND(2) 夹在 RXD(4)/TXD(1) 中间，pin-flags 有一枚横向小 GND2 旗与一枚旋转 90° 的竖排 5V_CAN 旗名落在两条信号线之间（未穿字、未叠字，tw=0、TX/RX 均 ≤2 弯，但视觉上该点较密）。后续可在不改引擎下微调电容与半径做小范围定向聚簇试验；若允许引擎减重，可给 pin-flags 旗序偏好加「横平小旗、避开两信号脚中线」权重（属引擎改动需另行批准）。
2. **R1–JP1 左侧窄平行段**：CANL（4 成员）铜线树在 JP1.2 抽头处形成两个窄矩形平行段（非电气短路环，TERM_MID 本身 15 长 0 弯）。可再微调 JP1 相对 R1 纵向错位 ±5 离线优化。
3. **隐藏值文字说明**：为达 0 穿字与 0 座位挪动，L1（51uH）与 R1（120Ω）值文字在提案中设为 valueVisible=false。若终验后希望补回，可在重载核对电气无误后经局部 edit 调整值属性显示/位置，不必重跑整页布局。
4. **主代理终验清单**：对推荐最佳页 `c932966cc6d93627`（备选对照页 `6e59b06dc6567350`）执行保存 → 关工程双 null → 磁盘重载 → 宿主 Protel2 43 脚逐脚分区对拍 + draw lint + 原生渲染 PNG 亲眼看。本代理未执行上述重载与导出操作。
