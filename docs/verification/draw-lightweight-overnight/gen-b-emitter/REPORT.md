# GEN-B-DRAW 电路 B（5V 分压偏置 NPN 射极跟随器 + 并联 RC 负载 + 电源指示）绘制报告

- 任务：`GEN-B-DRAW`（电路 B 唯一责任绘图子代理，全程独立提提案、离线筛选、≤3 轮真机新空白页落图并亲眼看原生 PNG 自纠）
- Worktree / 分支：`E:/boardwise/.tmp_wt/GEN-B-DRAW` / `swarm/gen-b-draw`（基线 `b78eb514d1901aeca7ab2e688655a0625fe2166b`，LW8 已合入）
- 目标工程：`test v4`（`/test v4`），仅在其 `Schematic11` 下由受控 `run_host_apply_gen_safe.py` 新建空白页落图；全程 `lock-run --name bridge-real` 全局串行
- 路线：`agent-adjusted`（`railMode: "pin-flags"`，未写 `netPolicies`，信号全走铜线，电源/地全走旗标）

## 1. 最佳页结论（推荐主代理做保存→关工程磁盘重载→Protel2 逐脚对拍 + 原生 PNG 终验）

- **最佳轮次**：第 3 轮（`r3`，提案变体 `d04`）
- **最佳 `pageUuid`**：`072a1cea56fabed5`
- **页名**：`P19`（父容器 `Schematic11` / `parentUuid=0ac57612ace0eb09`，`newPage.diffCount=1`，`emptyCheck.nonSheetComponents=0`）
- **最佳 `diskEsch2Path`**：`E:\LC Project\test V4\sch\Schematic11\p19.esch2`
- **落盘时 `diskEsch2Sha256`**：`83ced170c3f2e8a3d1525eaaf6d62065bafe81c384f3f2e9ac17804ba45ecb0b`（注：主代理后续保存/重载页内容若不变则一致；此处为本子代理交卷时读数）
- **`phase1_receipt.json` `ok`**：`true`；`drawApply.outcome`=`applied`；`sch.doc.save`=`true`；`protectedShaViolations`=`[]`
- **最佳页离线复跑 `draw plan` 读数**（`PYTHONPATH=E:\boardwise\src;E:\boardwise`、`BOARDWISE_NO_AUTO_DAEMON=1`、`--page-box 0,0,1170,825` 对 `best_proposal.json` 独立复跑，exit=0，耗时 0.70s）：`sum.ok=true`、`labels=0`、`wire_length=435`、`verdict=pass`、`hardViolations=[]`、`crossings=0`、`adjustments=[]`、`detour-last-resort=0`、软 `detour/detour-relaxed=0`、`notes=["segment-clean: removed 6 redundant sub-segments", ...]`。
- **最佳页真机 live `layout.json` 读数**：`labels=0`、`powerSymbols=12`（5 个 VBUS 旗 + 7 个 GND 旗）、原子线段 `segments=13`、`softMetrics.wire_length=435`、`crossings=0`、`verdict=pass`；与离线布局逐坐标一致。
- **live 回读核对**（`apply_result.json`）：`ok=true`、`guards.problems=[]`、`verification.action="sch.netlist (live) + sch.geometry (canvas)"`、`verification.live` 失配数=`0`、`verification.canvas` 失配数=`0`。本页共 22 个器件引脚，`verification.islands` 共 22 条引脚记录，按 `livePartition` 归并后恰好 **5 个独立连通分量**，用 `specId→designator` 映射还原成 `partId.pin` 后与 `circuit.json` 5 个网络成员做集合比对：**5/5 完全相等、无跨网混连、无漏脚**（机器断言通过）：
  - `VBUS`（5 脚，旗标命名网，`plannedName=VBUS`、`anchored=true`、`liveNames=["VBUS"]`）：`C1.1, J1.1, Q1.3, R3.1, R6.1`
  - `GND`（7 脚，地旗命名网，`plannedName=GND`、`anchored=true`）：`C1.2, C2.2, D1.2, J1.2, J2.2, R4.2, R5.2`
  - `BASE`（3 脚信号铜线网，按 pin-flags 不打标签，宿主自动网名 `$11N3`、`anchored=false` 属无名信号网正常态）：`Q1.1, R3.2, R4.1`
  - `EMIT_OUT`（5 脚信号铜线网，宿主自动网名 `$11N4`）：`C2.1, J2.1, Q1.2, R5.1, TP1.1`
  - `LED_A`（2 脚信号铜线网，宿主自动网名 `$11N2`）：`D1.1, R6.2`
- **最佳页（r3）`specId → 画布位号` 映射**（供主代理 Protel2 对拍时核对参考）：`C1→C58, C2→C59, D1→D28, J1→J15, J2→J16, Q1→Q12, R3→R81, R4→R82, R5→R83, R6→R84, TP1→TP4`。
  - 说明：共享测试工程 `test v4` 的位号池会自动避让其它页已占用的位号（SOP 坑 37「位号池在 plan 与 apply 之间会变」），因此画布上显示为 `J15/C58/R84/D28/R81/R82/Q12/R83/C59/TP4/J16` 而非提案位号；三个内部信号网无标签/旗标故由宿主分配 `$11N*` 内部网名（不影响导通关系，重载 Protel2 逐脚对拍按成员归属核对）。
- **最佳页为何优于 r1/r2**：三轮 `EMIT_OUT` 均为同一棵低折角树（13 原子段、0 交叉、0 网络标签、12 旗全落），但 r3 将母线五个节点（`R5` 支脚 x=565 → `Q1` 射极点 x=615 → `C2` 支脚点 x=665 → `TP1` 点 x=715 → `J2.1` 端点 x=765）调成**严格 50 单位等间距**（水平段全部在同一 `y=475` 直线上，`horiz_levels=1`），整图在页面上部水平居中（器件跨度约 x∈[250,785]，避开右下角标题栏禁区且不在一侧挤堆），`C1` 中心距 `J1` 收紧到 55（紧贴输入端子滤波），LED 型号字与分压支路净空充足。r3 线长 435 比 r2 多 35（因等节拍拉开了右湾间距 35→50），换来明显更匀称的工程图节奏，按「最终以真机 PNG 为准」选 r3 为最佳。
## 2. 全部轮次新建页 UUID 清单（含状态，无失败轮）

| 轮次 | `--case` | `pageUuid` | 页名 | `diskEsch2Path` | 父容器 | `receipt.ok` | `drawApply.outcome` | 状态与处置 |
| --- | --- | --- | --- | --- | --- | --- | --- | --- |
| r1 | `genB_r1` | `4e95a0bf7ce7b3dc` | P17 | `E:\LC Project\test V4\sch\Schematic11\p17.esch2` | Schematic11 | true | applied | 成功；保留作对比，不覆盖不删除 |
| r2 | `genB_r2` | `27873161b9908af9` | P18 | `E:\LC Project\test V4\sch\Schematic11\p18.esch2` | Schematic11 | true | applied | 成功；保留作对比，不覆盖不删除 |
| r3 | `genB_r3` | `072a1cea56fabed5` | P19 | `E:\LC Project\test V4\sch\Schematic11\p19.esch2` | Schematic11 | true | applied | 成功；**最佳推荐** |

本子代理真机共执行 **3 轮**（预算上限 3 轮），全部成功，**0 失败轮、0 锁等待超时重发、0 额外新建页**。全部 3 个新建页 UUID 均已在上方列全（供主代理汇总保留/待批清理清单）。

## 3. 各轮 `draw plan` / `draw apply` / 保存与保护读数

| 指标 | r1 | r2 | r3（最佳） |
| --- | --- | --- | --- |
| 离线预筛 `sum.ok` / `labels` / `detour-last-resort` | true / 0 / 0 | true / 0 / 0 | true / 0 / 0 |
| 离线预筛提案变体与座位调整数 `adjustments` | b11 / 0 | c03 / 0 | d04 / 0 |
| live `draw plan` `sec` / `ok` | 4.5s / true | 5s / true | 5.2s / true |
| live `draw apply` `sec` / `outcome` / `guardsProblems` | 43.9s / applied / [] | 45.4s / applied / [] | 43.5s / applied / [] |
| 落图各阶段耗时（ms）：parts / attributes / wires / flags / verify / render | 11829 / 4801 / 4602 / 8523 / 6701 / 2783 | 10881 / 4541 / 4634 / 10367 / 6888 / 3314 | 10261 / 4358 / 4429 / 10084 / 6605 / 2897 |
| 外层 `lock-run` 包装总墙钟（s） | 65.4 | 69.2 | 66.2 |
| `sch.doc.save` `saved` | true | true | true |
| live `layout.json` `wire_length` / `segments` / `powerSymbols` / `labels` | 405 / 13 / 12 / 0 | 400 / 13 / 12 / 0 | 435 / 13 / 12 / 0 |
| live `crossings` / `hardViolations` / `verdict` | 0 / [] / pass | 0 / [] / pass | 0 / [] / pass |
| live `verification.live` / `canvas` 失配数 | 0 / 0 | 0 / 0 | 0 / 0 |
| `phase1_receipt.json` `ok` | true | true | true |
| 保护页磁盘 SHA 快照数（before）/ `protectedDiskOk` | 27 / true | 28 / true | 29 / true |
| `Schematic2/p14.esch2` 与 `Schematic2/p16.esch2` SHA 未变 | true / true | true / true | true / true |

补充：三轮保护快照数依次为 27（基线全部受保护既有页）、28（含 r1 新增 P17）、29（含 r1/r2 新增 P17/P18），每轮 `before` 中所有键与 `after` 逐一比对差异均为 **0**，只新增当轮一张新页 `.esch2`。

## 4. 每轮亲眼看原生 PNG 的自纠记录与问题清单

### r1（`P17`，`4e95a0bf7ce7b3dc`）——首稿验证拓扑与座标契约
- 离线探索过程（真机前完成，不占真机轮次）：先跑了 1 个探针案 + `batch1`（24 变体）+ `batch2`（20 变体）纯离线 `draw plan` 筛选（全部单进程顺序执行、`Popen.communicate(timeout=25)`，未碰 bridge）。
  - `batch1` 发现 `BASE`（R3/R4 均 `rot=270` 上下共轴，中点水平直连 `Q1` 基极）与 `LED_A`（`R6` `rot=270` 上、`D1` `rot=90` 下正对，20 单位直导线）天然 0 折角；`EMIT_OUT` 因首段桩端点不同高（`y_mid-y_load=100` 时 `R5/C2` 桩端在 `y_load+35`、`Q1.2` 桩端在 `y_mid-35`）被贪心种子对搭成两层台阶（图论折角 4–5）。
  - 推导改为 **`y_mid - y_load = 70`、母线 `y_bus = y_mid - 35`、`TP1` 取 `rot=90` 置于 `y_bus + 35`**，使 `R5.1`/`C2.1`/`Q1.2`/`TP1.1` 的首段 15 单位桩端与 `J2.1`（`yj2 = y_bus - 5`）全部落在同一水平线 `y_bus` 上，`batch2` 将 `EMIT_OUT` 压成标准 Π 形并联上汇 + T 接母线，于是把最优 `b11` 送 r1 真机。
- **亲眼审 r1 原生 PNG（`apply_render.png`）逐岛结论**：
  1. 电源/指示区：`J11`（J1）VBUS 旗朝上、GND 旗在左下，极性对；`C54`（C1 100nF）竖放 VBUS 上 GND 下；`R76`（R6 1k）→ `D26`（D1，A 在上接 LED_A、K 在下接地旗）竖直串联链完全正确，`KT-0603R` 型号字清晰无遮挡。
  2. 偏置与核心：`R73`（R3 10k，pin1 VBUS 在上）与 `R74`（R4 10k，pin1 BASE 在上、pin2 GND 在下）共轴对称，中点红节点水平短直连 `Q10`（Q1 S8050）基极；集电极直上接 `VBUS` 旗，发射极直下 T 接 `EMIT_OUT` 母线（中点红节点）。
  3. 负载与输出：`R75`（R5）与 `C55`（C2）对称竖放挂于发射极下，下端各自 GND 旗分离不挤；`TP2`（TP1）在母线上方短直下落 T 接；`J12`（J2）pin1 沿水平直线直连 `EMIT_OUT`、pin2 短 L 桩接地旗不碰 pin1 线。
  4. **发现的可改进问题**：① `C1` 距 `J1` 中心距 100，未充分体现「C1 紧贴 J1 滤波」，且 `J1` 值隐藏而 `C1` 独立在右留出一道偏宽空档；② 左三组横向总跨度偏大（`span_x` 约 570，整体偏页面左半侧 x∈[90,690]）；③ `EMIT_OUT` 母线上 `C2` 支脚 T 点与 `TP1` T 点间距 40、左端 `R5` 点距 45，节点节拍略不齐。r1 自评分 **82/100**。

### r2（`P18`，`27873161b9908af9`）——收紧左组输入滤波贴位
- **针对 r1 自纠改动**：保持 `EMIT_OUT` 与 `BASE` 已验证的线段数与拓扑结构（锁定离线 `{BASE:3, EMIT_OUT:8, LED_A:1}`、12 原子母线结构、`BASE`/`LED_A` 0 折角），离线 `batch3` 12 变体中加入 `D1` 原生 `KT-0603R` 型号字保守估算框做防穿字检查，选定全 `clean=True` 且线长最短的 `c03`：`C1.x` 从 210 收到 175（`J1` 在 120，中心距 55 紧贴 J1），LED 链移到 `x=260`，分压对移到 `x=370`，右湾 `s=45`、`TP1` 偏 `xe+s+35`。
- **亲眼审 r2 原生 PNG（`apply_render.png`）逐岛结论**：
  - `C56`（C1）已紧贴 `J13`（J1）右侧，VBUS/GND 旗上下对齐不挤；`R80`→`D27` LED 链与 `C56` 文字、与分压对 `R77/R78` 之间均有干净白区，`KT-0603R` 未碰任何线；分压中点直连 `Q11` 基极、集电极直上 VBUS、发射极直下并联 `R79`/`C57` 中点均正确美观；全部 12 旗无倒置无压线。
  - **遗留可提升点**：① 收紧后整图更偏左（器件 `span_x=510` 但主体落在 x∈[100,640]，页面右侧 4–6 区大片空白，版面重心偏左）；② `EMIT_OUT` 上 `C57` 支脚 T 点与 `TP3` T 点相距 35、`TP3` 距 `J14.1` 40，三个红节点间距 45/35 不如等距匀称。r2 自评分 **86/100**。

### r3（`P19`，`072a1cea56fabed5`）——等节拍母线与版面居中（选为最佳）
- **针对 r2 自纠改动**：保留 r2 左组紧凑关系（`J1`→`C1` 间距 55、`J1`→LED 间距 55/140 比例微调），离线 `batch4` 将 `EMIT_OUT` 上五个连接节点设计为严格等差：`R5.1` 在 `xe-s`、Q1 射极在 `xe`、`C2.1` 在 `xe+s`、`TP1.1` 在 `xe+2s`、`J2.1` 在 `xe+3s`；从 `s=55` 全 50 等分候选中按单水平母线（`horiz_levels=1`）与低线长选出 `s=50` 的 `d04`（并整体右移使电路居中于页面上部）。
- **亲眼审 r3 原生 PNG（`apply_render.png`）逐岛结论**：
  1. **输入/电源区**：`J15`（J1）VBUS 旗在上、GND 旗在下左，`C58`（C1）紧贴其右竖放（上 VBUS、下 GND），`C58`/`100nF` 文字清晰；`R84`（R6）→ `D28`（D1，A 上 K 下）→ GND 链干净垂直，`KT-0603R` 右端距分压支路竖线约 50 单位净空，无任何线穿字。
  2. **分压偏置与射随核心**：`R81`（R3，pin1 VBUS 上）与 `R82`（R4，pin1 BASE 上）严格共轴上下对称，中点红节点水平直连 `Q12`（Q1）基极（B 在左）；`Q12` 集电极 C 直上 `VBUS` 旗，发射极 E 直下母线正中的红节点，`Q12`/`S8050` 字样在右侧无遮挡。
  3. **并联负载与输出**：`R83`（R5）与 `C59`（C2）对称并排竖放，关于 Q1 射极轴对称，上端汇于一条笔直的水平 `EMIT_OUT` 母线，下端各自 GND 旗朝下且间距 100 很舒展；母线上红节点依次等距 50 排布（Q1 射极 → C2 → TP1），`TP4`（TP1）在上方短直下垂 T 接、`TP4`/`5003` 字清晰；最右水平直通 `J16`（J2）pin1，pin2 GND 旗落在下方偏左、与 pin1 水平线完全分离。
  4. **逐脚极性复核（对照 `circuit.json` 与 `pin-facts.md`）**：`D1` A→`LED_A` 连 `R6.2`、K→`GND`；`R3.1`→`VBUS`、`R3.2`→`BASE`；`R4.1`→`BASE`、`R4.2`→`GND`；`Q1.1(B)`→`BASE`、`Q1.3(C)`→`VBUS`、`Q1.2(E)`→`EMIT_OUT`；`R5.1`/`C2.1`→`EMIT_OUT`、`R5.2`/`C2.2`→`GND`；`J1.1`→`VBUS`、`J1.2`→`GND`；`J2.1`→`EMIT_OUT`、`J2.2`→`GND`；`TP1.1`→`EMIT_OUT`。**全部与源网表一致，且经 live `sch.netlist`/`sch.geometry` 回读 `verification` 0 失配确认**。r3 自评分 **90/100**。

## 5. `valueVisible` 选择与实际效果

- 电阻/电容 `R3, R4, R5, R6, C1, C2` 全部 `valueVisible: true`（遵守 S-21 R/C 位号与值永不隐藏）：三轮 PNG 上 `10k/1k/100nF` 值均清晰显示在器件右侧，零压线。
- 三极管 `Q1`（`S8050`）、LED `D1`（`KT-0603R`）、测试点 `TP1`（`5003`）均 `valueVisible: true`：这些短值文本在 r3 PNG 上均实际渲染且位置干净（`Q12/S8050`、`D28/KT-0603R`、`TP4/5003` 两组字均清楚可读），故保持显示。
- 端子 `J1, J2` 取 `valueVisible: false`：其 profile `valueRow` 为长字符串 `KF301-2P接线端子`，若开启会在密集引脚/旗标走廊下方打印长型号串；三轮提案均显式写入 `valueVisible: false`，且三轮原生 PNG 上 `J11/J13/J15` 与 `J12/J14/J16` **均只显示位号、未打印长 value**（位号始终显示未隐藏）。

## 6. 未解决瑕疵与剩余风险

1. 小瑕疵（不影响电气与可读性）：`J1` pin2（GND）因 `rot=0` 脚朝左、pin1 旗在上，GND 旗原点紧贴 pin2 尖，GND 横杠右端与端子框左侧 `2` 脚号视觉距离较近（未重叠、未压字）；`J2` pin2 GND 为避开 10 单位上方的 pin1 `EMIT_OUT` 水平线走了短 L 形 stub 向下挂旗（属端子双 10 间距脚的常规画法）。
2. 版面风格说明：电路按 S-01 集中放在页面中上部 B 区横带（`y` 约 410–570），下方至标题栏上方大片留白（标题栏 S-01 禁区 `[460,10,1160,190]` 内 0 器件、0 线、0 旗、0 文字）。
3. 宿主位号自动偏移：如第 1 节所述，画布位号因工程位号池去重显示为 `C58/C59/D28/J15/J16/Q12/R81/R82/R83/R84/TP4`；主代理重载后做 Protel2 逐脚对拍时请按 `partId/specId` 与本报告给出的映射（或直接按 5 网成员集合与 LCSC/值）核对，勿按未分配的提案位号字符串硬匹配。
4. 本子代理按纪律**未自行关闭/重开工程、未自行跑 Protel2**（留给主代理串行重载终验）；真机保存后即时 live 网表/几何回读已 0 失配，但最终「关工程磁盘重载 + Protel2 + 原生 PNG」闭环以主代理重载后实测为准。

## 7. 纪律与红线自查确认

- **只写 `Schematic11` 新建空白页，未碰 `P14`/`P16`/`P1–P6` 与参考页**：三轮 `run_host_apply_gen_safe.py` 回执 `ok=true`、`protectedDiskOk=true`、`protectedShaViolations=[]`；保护快照中 `Schematic2/p14.esch2` 与 `Schematic2/p16.esch2` 以及 `Schematic2/3/4/6` 和全部既有 `Schematic11` 页磁盘 SHA-256 前后逐字节一致（各轮重算差异 0）。r1 回执 `activeBefore.uuid` 为 `7f2b02953860f950`（P14，位于 `Schematic2`）只是脚本启动前宿主原有焦点记录；脚本随后 `sch.doc.new` 新建本批新页并把写动作只落在该新页上，从未对 P14/P16/P1–P6 发送任何打开修改、删除、绘制或保存动作，磁盘 SHA 实测未变。
- **无越权进程/GUI 操作**：未 `taskkill`、未启动/关闭/重启 `lceda-pro.exe`、未用 CUA、未 `sys.set_document_source`、未自行直调 `bridge call` 写动作、未重启或 kill daemon（daemon 61190 正常服务）；全部真机写严格走 `lock-run --name bridge-real` 包装的 `run_host_apply_gen_safe.py`。
- **信息与文件域隔离**：只读了任务书允许的 3 个 `gen_emitter_follower` 输入文件、本任务 `gen-b-emitter-pin-facts.md`、仓库 SOP/`boardwise-draw` skill/`schematic-style-spec.md`、只读的包装脚本与引擎源码（用于核实桩端与障碍契约）；未读取任何 `easyedatool`/`easyeda-agent`、`.tmp_b_side`、横评目录、`s2_r0/s2_r1`、其它 `lw8_inputs` 电路目录、`sealed/`/`result_*.json`/`expected_pins*`/`cmp_*`、另一代理 worktree/脚位表或历史提案；临时脚本与草稿全部放在 worktree 外 `E:/boardwise/.tmp_a_side/lightweight_overnight/gen_work/genB_emitter/`，真机 `out-dir` 只在 `gen_runs/genB_emitter/r1..r3`；未改 `src/`、`tests/`、`AGENTS.md`、`SKILL.md` 或共享工具脚本。

## 8. 本目录交付文件清单

- 三轮提案：`proposal_r1.json`、`proposal_r2.json`、`proposal_r3.json`
- 最佳轮（r3）证据副本：`best_proposal.json`（同 `proposal_r3.json`）、`best_plan.json`、`best_layout.json`、`best_native.png`、`best_receipt.json`（均取自 r3 真机 `out-dir` 原文件拷贝）
- 本报告：`REPORT.md`
