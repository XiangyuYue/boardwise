# DRAW-DEV02-R3 — DEV-02 全值可见 + 正地旗 + 紧凑责任绘图报告

- 责任绘图子代理：本轮唯一 DEV-02 R3 绘图子代理（未改 `src/**`、`tests/**` 与共享台账，未跑 pytest，未读 B 侧/easyedatool/校准答案）。
- 引擎与 worktree：`E:\boardwise\.tmp_wt\draw_dev02_r3`，分支 `task/draw-dev02-r3`，基点 `f7147d0c95a662335d7a90484f71aaaa22e7d3e5`（含 LW1–LW5-SOFT）。
- **最佳推荐 `pageUuid`**：`b676274c930e028a`（Schematic11 下由 `run_host_apply.py` 经 `sch.doc.new` 新建的空白页；宿主标题栏页码显示 `P10`，与 `Schematic2` 的参考页 `P10` 不同。参考页 SHA 核对 `p10ShaMatchesKnown=True`，全程未打开/修改任何既有页。）

## 1. 拓扑与本轮设计思路

精确按任务书 14 网拓扑（`CAN_TX/CAN_RX/3V3/GND1/CAN_TX_BUS/CAN_RX_BUS/5V_CAN/GND2/STB_S/CANH_PHY/CANL_PHY/CANH/CANL/TERM_MID`）做 `agent-adjusted` 紧凑座位提案。

针对主代理亲审 P9（`pageUuid=c932966cc6d93627`）指出的 4 处缺陷：
1. **参数值被藏**：14 个器件提案 `valueVisible` 全部置 `true`（P9 藏了 `L1`/`R1`）。LW5-SOFT 按真实 value 宽建模后，原生 PNG 中 `R1`（画布 `R79`）清晰显示 `120Ω`；`L1` 模型 value 文本为 `51uH`，但宿主画布 `L12` 的 Value 属性渲染为库内长型号串 `ACT45B-510-2P-TL003`（见 §4 残余瑕疵）。
2. **地旗倒置**：将 `J2` 从 `rot=180, mirror=true` 改为 **`rot=0, mirror=false`**（引脚仍在左侧朝 `L1`，`1(CANH)` 上、`2(CANL)` 中、`3(GND2)` 底）。原生 PNG 实测 `J2`（画布 `J18`）上方倒悬地旗消失，pin3 下方为**正立向下 GND2 符号**，`GND2` 全网 `rotation=180` 清零。
3. **`R1` 左侧 CANL 窄矩形与紧凑度**：本轮 `L1–J2` 中心距由 P9 的 **255.05** 收到 **190.07**（`L1=(645,490)`、`J2=(835,495)`），离线**实测 `detour-relaxed=0` 且 `detour-last-resort=0`** 才上真机。
4. **`D2` 朝向尝试记录**：离线尝试 `D2` 改 `rot=270` 下挂正地旗，在 `L1` `r180/m1` 既有走廊下与 `JP1.2/L1.3` 争通道导致 `unroutable_net`（未达标绝不上真机）。本轮 `D2` 仍为 `rot=90`，其 GND2 旗变为 `rot=0`，但 glyph 盒 `[y-19,y]` 落在顶脚与器身之间（`571..590`）仍挤在位号处，如实列入残余瑕疵。

## 2. P9 vs R3-R1 对比表（同口径读 `layout.json`/`plan.json`）

| 指标 | P9（`c932966cc6d93627`） | R3-R1（`b676274c930e028a`） |
|---|---|---|
| 提案 `valueVisible=true` | 12/14 | **14/14** |
| GND 旗 rotation 分布 | GND1: r0×3, r180×1; GND2: r0×6, r180×1, r270×1 | **GND1: r0×3, r180×1; GND2: r0×7, r270×1** |
| 离线 `detour-relaxed` / `detour-last-resort` | 0 / 0 | **0 / 0**（宿主 `draw plan` 内也 0 / 0） |
| 离线 `ok` / `hardViolations` / `labels` | True / 0 / 0 | **True / 0 / 0**（`verdict=pass`） |
| 总线长 `rawSegSum`（段数） | 1250.0（47） | **1185.0**（48） |
| `CAN_TX_BUS` 线长 / 主干最大折角 | 95.0 / P9 简报称各 2 弯 | 100.0 / 4 |
| `CAN_RX_BUS` 线长 / 主干最大折角 | 115.0 / 2 | 110.0 / 2 |
| `TERM_MID` 线长 | 15.0 | **20.0**（≤25） |
| `L1–J2` 中心距 | 255.05 | **190.07** |
| 去耦距离（脚到脚） | {'C1.1-U1.1': 92.2, 'C2.1-U1.1': 105.5, 'C3.1-U1.8': 81.4, 'C4.1-U2.3': 75.0} | {'C1.1-U1.1': 92.2, 'C2.1-U1.1': 105.5, 'C3.1-U1.8': 81.4, 'C4.1-U2.3': 71.1} |
| 真机 `draw apply` | `applied` | **`rc=0, outcome=applied`**，`guardsProblems=[]`，宿主段与离线一致 = **True** |

> 折角与目标差距如实披露：`U2.y` 从 495 改到 490 后 `CAN_TX_BUS` 中段多绕了一个 5 单位小凹口，主干折角 4、`RX_BUS` 折角 2（合计 6），未达到简报 §4“弯数合计 ≤2”的理想目标（两网各自长度 ≤175 均满足，全图无大回环、跨网交叉为 0）。因剩余墙钟预算需保证证据提交与 `closeout` 硬验收，第 1 轮亲审后即按 ≤3 轮上限内的 1 轮收敛交付，未硬凑第 2 轮。

## 3. 亲眼原生 PNG 自审（`best_native.png`）

- **左输入/隔离**：`J1`（`J17`）两信号短 Z 平行进 `U1`（`U44`）不交叉；`C1/C2` 去耦电容在上贴 `3V3` 旗、下方 GND1 正立；唯一 `rot=180` 地旗在 `J1.3` 上方。
- **`U2` 侧**：`C3/C4` 下挂 `5V_CAN` 旗、GND2 向下正立；`R2`（`R80`）`10kΩ` 清晰、GND2 正立；`U1–U2` 之间仍有 1 个 `rot=270` 侧向 GND2 旗与 `5V_CAN` 旗名略近。
- **右侧**：`J18`（即 `J2`）1/2/3 自上而下、底部 GND2 正立旗干净利落；`R79` 显示 `120Ω`；`JP8` 串联 `TERM_MID` 短直；`D32`（即 `D1`）挂在下方支路，`SMBJ24CA` 与正立 GND2 非常干净；整张无 U 形大回环。

## 4. 残余瑕疵与下一步最小动作

1. **`L1` 宿主 Value 长型号串碰 `120Ω`**：模型 value 是 `51uH`，宿主 `L12` 却画出 `ACT45B-510-2P-TL003`（模型文字框按 `51uH` 宽算，预判不到宿主 MPN 长度），右端压到 `R1` 值/结点。建议主代理先核对 `draw apply` 给宿主 `Value` 属性写入了 MPN 还是 value 的映射；座位侧可把 `R1` 与 `L1` 水平净距拉到 ≥60–70。
2. **`D2` 顶部地旗挤位号**：最小改进是把 `L1` 改 `rot=0, mirror=false`（右出 CANH 上、CANL 下与 `J2 r0/m0` 完全同向）并联动微调 `JP1/R1/D2`，让 `D2 rot=270` 短桩挂在下方 CANL。
3. **剩 1 个 `180` GND1（`J1.3`）与 TX/RX 折角**：`J1` 改 `r0/m1` 局部搜索遇到 `CAN_TX` 走廊绕路；下次可将 `U2.y` 恢复 495 消除 TX_BUS 小凹口，并给单次离线评估设 ≤20s 超时截断避免失败候选三轮重试拖时。

## 5. 路径与纪律声明

- 主仓真机输出目录（行内路径）：`E:/boardwise/.tmp_a_side/lightweight_overnight/dev02_r3/r1`
- 离线准入 CLI 留档：`E:/boardwise/.tmp_a_side/lightweight_overnight/dev02_r3/work/off0_plan.json`、`off0_layout.json`、`off0_sum.json`（worktree `PYTHONPATH` + `BOARDWISE_NO_AUTO_DAEMON=1`）。
- 本代理按任务书未做关工程/磁盘重载/Protel2/终验 `draw lint`，交主代理统一终验。
- 声明：未重启立创 GUI、未拉起 `lceda-pro.exe`、未用 CUA、未改引擎代码、未碰 `Schematic2/3/4/6` 参考页和既有 P1–P9 页。
