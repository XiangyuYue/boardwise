# 2026-12-27 通宵轻量化转型成果汇总（删减闸与规则 · 把图真正画出来）

> 岳 2026-12-27 约凌晨 1 点指令：「建立一个目标，一直执行下去」「明天早上我会来看你一晚上的成果，再给出下一步的方案。今天晚上主要就是对我们的闸和各种规则进行删减和优化，我们要把图给画出来。」
> 路线遵循 AGENTS.md §0.2/§0.3/§0.6：整图初稿主链走轻量 `agent-adjusted`（`draw plan --agent-proposal` → `draw apply`），`draw compile` 自动编译链降为可选草稿器；不堆测试矩阵，只做秒级文档自检与真机闭环；每步同批原位同步文档。

> **后续四点执行更新（2026-12-27 上午）**：岳批准的四点后续方案执行结果已单独成文——见 [APPROVED-4-ITEMS-REPORT.md](APPROVED-4-ITEMS-REPORT.md)（9 张测试/草稿页已清理并经重载确认（含后续草稿页 `P17`）；`draw apply` 真机从 591.8s 提速到 **63.2s**；7 个真 B 类回归已由引擎修好原测试全绿；局部裸 `--move` 旗附着线真机未打通已安全回退）。

## 0. 一句话结论（先看这里）

- **图画出来了，而且过了完整真机闭环**：DEV-02 最佳页在立创 V4 `test v4`（`Schematic11` 下 **`P14`**，`pageUuid=7f2b02953860f950`）经主代理亲自做**宿主保存 → 关工程双 null → 从磁盘重载**后，**Protel2 逐脚对拍 43 脚 / 14 网全过（0 偏差、0 旗名错、3 负控全抓）**，原版 `draw lint` 离线全量（`skipped=[]`）与活页均 **`ERROR=0, WARN=0`**。器件紧凑、无大 U 回环、参数值完整显示。
- **两张不同的电路都拿到了「重载后 Protel2 逐脚全过 + 原版 `draw lint` 0 ERROR / 0 WARN」**：除上面 DEV-02 `P14` 外，全新电路 **DEV-01（USB-C 电源保护）最佳页 `P16`**（`Schematic11` 下，`pageUuid=3d88501cd7d4bbb0`）经同样磁盘重载后 **Protel2 43 脚 / 8 网全过（含 `VBUS/5V_OUT/GND` 旗名全对）**、原版 `draw lint` 离线全量与活页均 **`ERROR=0, WARN=0`**，阻值完整显示，达到岳「先做到 40–50 分能用的图」的目标（视觉约 50–55 分，细节见 §4.2）。
- **没用“改松检查尺”骗绿**：`readability.py`、`drawlint.py`、`textmetrics.py` 从今晚减重起点（`5f995af`）到当前 `main` **git diff 为 0 行**。我们删掉的是**规划/编译过程中拿模型文字框和内部可读性模型提前拒图、反复搬线掰弯导线的过程闸**，保留 5 个电气/物理硬底线。
- **主链通用性经两张不同电路实测**：DEV-02（CAN 隔离收发，14 器件/14 网）与 DEV-01（USB-C 电源保护，14 器件/8 网）都由独立的责任绘图子代理提案、在不改引擎代码的前提下画到上述双绿标准。
- 所有代码与证据只合入**本地 `main`**（未 push），立创 GUI 主进程（PID **71540**）与 daemon 全程未重启，参考页 `Schematic2(P10–P25)/Schematic3/4/6` 零改动（P10 `.esch2` SHA-256 始终为 `6528e89bcbfc8edd7b535478968a551f7d3fe0c4c85650f59ad29073faae0f56`）。

## 1. 删掉了哪些闸、规则与多 pass（按合并波次）

### 统计口径（本地 `main`，未 push）
以今晚 LW1 合入前基线 `5f995af` 到当前 `HEAD` 做 `git diff --numstat -- src/`：

| 文件 | 新增行 | 删除行 | 净变化 | 说明 |
| --- | ---: | ---: | ---: | --- |
| `src/boardwise/engines/drawcompiler.py` | 97 | **368** | **-271** | 真净删：删掉搬线阶梯、软底闸、feedback 重搜等拒图规则 |
| `src/boardwise/engines/agentadjusted.py` | 845 | **313** | +532 | 删掉 313 行文字硬墙/座位文字冲突/全局毒化；同时新增碎线图论清理、旗三遍防叠、文字局部柔性平移等**后处理几何函数**（只优化坐标、不拒图） |
| `src/boardwise/engines/drawapply.py` | 150 | 0 | +150 | 新增 `agent_direct_plan` 1:1 直译器，**运行时彻底绕开千行 `module_plan` 改写与拒图链** |
| `src/boardwise/engines/addcomponent.py` | 16 | 11 | +5 | 切边 bug 修复（LW3 + LW4-PATCH） |
| `src/boardwise/engines/patchpin.py` | 24 | 14 | +10 | 切边 `.runs` 修复（LW4-PATCH） |
| `src/boardwise/cli.py` | 4 | **7** | -3 | 删掉内层与外层两次 `module_plan` 试跑，改调 `agent_direct_plan` |
| **合计** | **1136** | **713** | **+423** | 行为上砍掉了大批拒图规则与多 pass；行数未全净减是因为 `agent-adjusted` 增加了非拒图的局部几何清理/避字后处理 |

> 诚实说明：我们不把「代码总行净删」当幌子。`drawcompiler.py` 确实净删 **271 行**；`agentadjusted.py` 删除的是**会导致拒图和掰弯导线的规则行**，新增的是**事后把已画铜线合并拉直、把穿字局部挪开的非拒图几何处理**（任何异常或连通不等价都回滚原结果）。

### LW1-CORE（commit `522e292d`，合入 `1cb4a823`）——`agent-adjusted` 不再经过编译改写器
- `cli.py` `draw plan --agent-proposal` 改调 `drawapply.agent_direct_plan`（`drawapply.py` 新增约 150 行）：把 `layout.segments` **1:1** 转成 `PlanDrawWire(purpose='')`、`power_symbols` 转 `PlanDrawFlag`，复用 `assign_designators`/`islands_from_circuit`/`_preconditions`/`_postconditions` 直接产 `draw-module`；**删掉了内层与外层两次 `module_plan` 试跑**（不再让 1004 行 `module_plan` 改写提案座位或拒图）。仅当 `layout.labels` 非空时才回退一次 `module_plan`（我们默认 ruling A 内部信号全铜线，`labels` 为空）。
- `_al_gate_violations_split` 终闸收敛到 5 个硬 kind：`_AL_HARD_GATE_KINDS`（`netlist-partition-mismatch`、`nc-pin-connected`、`wire-through-body`、`out-of-page`、`user-lock-violated`）；其余（`text-overlap`、`text-on-wire`、`pin-text-press`、`dangling-wire-end` 等）降级写 `soft: ` 进 `notes`，不再一票否决。
- `_al_build_field` **删掉全部模型文字框 `tboxes` 和他网旗名 `row` 硬墙**（保留器件本体、标题栏 keepout、基线框、旗 glyph 与异网引脚/铜线——即物理不短接、不穿本体的底线保留）；删掉 `drawcompiler` 惰性 import 与 cap 逻辑。
- 删掉 `_al_commit_segments_tx` / `_al_check_new_segments` / 旗直贴 / 标签落位里的 `text_consistency_problems()` **全局文字毒化**（以前一处模型文字重叠就毒化整网布线导致拒图/绕远）。
- 新增 `_al_manhattan_detour_ok`（路径超 `1.25*M+15` 不采纳换锚点；整轮失败才放宽 `1.6/40` 记 `detour-relaxed`）与 `_al_projection_targets` 投影点排前，减少盲目绕圈。
- `plan_agent_adjusted_layout` 内层 `_al_module_plan` 调用删除。

### LW2-COMP（commit `588d6e62`，合入 `bc98ca2f`）——编译器第一刀，净删 193 行
- `drawcompiler.py` 新增 `GATE_HARD_KINDS`（同样 5 个硬 kind），`single_module_gate_violations` 与 `island_gate_violations` 只把 5 硬 kind 放进 `refusing`，其余全进 `tolerated`；**删除 `ISLAND_GATE_TOLERATED_LIMITS` 超帽整批连坐拒图**（`text-on-wire` 超 10 条整批拒之类规则不再生效）。
- **删除 `NAME_ESCAPE_ROUNDS` 文字搬线逃逸阶梯**（就是为躲模型文字框把直导线反复搬出折角/大回环的循环）与 `_text_label_repair_boxes` 递归重建、标签重排 `label_text_reseat` 递归回路——改为单次 `grade` + 硬闸过滤。
- **8 处文字/标签/旗组中途预拒 `return None` 安全降级为 `lightweight:` note 继续构建**（`_part_texts`、`_pre_group_label_lanes`、`_apply_flag_groups`、`_lead_lane_reservations`、`_flag_group_audit`、`_local_label_carriers`、`_reseat_crossed_labels`、`_riding_label_failure`）；`_overflow`/`_region_failure`/出框重叠物理拒绝保留。
- **0 候选五层救援重搜砍到只在 0 候选时跑 1 轮 widened**（删掉多轮二维座位轮、`_topology_round`、三重局部修复重跑）。
- 删掉把文字模型框塞进布线器硬障碍 `router.boxes`（`solids.append(text.bbox)` / `solids.append(host)`）的两行——文字框不再逼布线绕大弯。
- 文档同步 `docs/draw.md`（`## Preflight` 标题顺序与 preflight claim 字面原样保留）。

### LW3-OBST + LW4-PATCH（commits `361d626b`、`9dce1f3e`）——修掉底层假斜线障碍逼出的绕路与 `no_clean_route`
- **根因 bug**：活立创扁平 `state.Line` 偶数点坐标是**分段端点对** `(p0,p1),(p2,p3)…`（`drawlint` 早年 24/24 SVG 实测证实），但底层三处却用 `zip(points, points[1:])` 当连续折线切，产生根本不存在的**假对角线**和相邻段之间的**假跨段连接线**，塞进 `ObstacleField.edges` 当墙。
- LW3 修 `addcomponent.avoid_from_geometry`（供 `edit apply` 普通补线、`patch_pin` 补线、`insert` 补线、`moveblock._redraw_field` 四处补线/移动重布线）：扁平偶数点成对切、奇数点连续路径切、嵌套 `[[x,y],...]` 保持连续切。真实页实测消除 **28 条假边（13 假斜线 + 15 假正交跨段）**，0 误删真实边。
- LW4-PATCH 审计全部 23 处调用点（确认入参全是 `geometry` 字典、0 个裸点列入口），给 `patchpin.WireSegment` 加 `.runs` 属性，仅边消费处（`addcomponent._wire_segments` 落点/投影 2 处 + `patchpin` 的 `through`/`wires_through_pin`）改走 `.runs`，`.points` 顶点身份完全不变（`cli.py` 零改动）。真实页测试边数 **101 → 49 条真非零边（斜线 16→0，假跨段正交 36 条清零，0 幻影、0 漏真）**，`occupied_points` 假采样点 1040→620，消掉 1 处假 T 连接误报。
- `docs/draw-agent-assets.md`、`docs/draw.md` 同批同步。

### LW4-SEG（commit `6c7a1690`，合入 `5fb9d529`）——消灭同网碎线来回重叠与旗名叠框（零新增拒图）
- `_al_finalize_segments_graph`（在 `_al_build_layout` 入口执行）：同网线段拆成正交原子边去重 → 剪除非锚点（非引脚/非旗锚点）度 1 废枝 → 非保护度 2 顶点做极大共线合并；用并查集验证**锚点连通分区严格等价**，不等价或异常自动回退该网原段。效果：DEV-02 同网共线重叠对 **4 → 0**，消灭 `STB_S` 15×10 区域来回画 3 段、`CANH` 5 段叠走的双线乱象，最长单折线 215 → 130。
- 电源旗位改 `clean → glyph_only → original` **三遍制软偏好**：优先挑不与已有旗 glyph 或旗名 `row` 框叠压的位置，找不到干净位置逐级退回原逻辑——数学上保证**原本能放的旗 100% 仍能放（零新增拒图）**。实测 `5V_CAN` 旗名框 `row-row` 重叠 **1 → 0**，穿旗名线 **2 → 0**。
- 新增有界内部桥接段平移 `_al_nudge_text_crossings`（只挪两端非锚点且仍焊在同网铜线上的内部直段，穿字严格减少、链长增量 ≤20、异常整体回滚，≤30 段/≤1s），文字软避让不引大绕路。

### LW5-SOFT（commit `e2fe3392`，合入 `f7147d0c`）——删模型文字座位冲突与假宽 `value` 框，少给 0 分拒图
- `_al_part_geom` 删掉 `value` 文字框宽按 `max(value, title/MPN)` 虚增的规则：电阻电容 `value` 框从 ~63–75 单位（按 MPN `0402WGF1200TCE` 算）降到 **17.1 / 17.9 单位**（按真实 `120Ω`/`51uH` 宽度算，和真机 R/C 渲染的 `={Value}` 对齐）。
- `_al_part_conflicts` **删除全部 4 类模型 `text_boxes` / `pin_boxes` 冲突**（文字框出框/压本体/互叠不再挪动器件网格座位！保留本体出页、标题栏 keepout、本体间 8 单位物理净距、引脚尖端互重/插体等物理安全冲突与用户锁）。实测 Case B 全值可见时座位挪动 `adjustments` **1 → 0**，老提案挪动 **2 → 0**。
- 非锁定座位在搜索半径内无物理净距候选时，退回**原提案坐标 + `soft:` note**（不再整图报 `unsat_placement` 0 分拒图；用户锁座位仍硬保护）。
- 电源旗放置首轮失败从立即 `return` 改为 `continue` 跨轮重试；铜网主路径前两轮仍严用 detour 1.25/1.6，**仅第 3 末轮允许 2.0/80 保底出图**（note 记 `detour-last-resort`，防紧凑座位 `unroutable_net` 0 分拒图）。配套在 `_al_flag_respects_pin_exits` 增加候选 glyph 避开已提交铜线检查（只跳坏候选，不拒图）。
- 实测 `L1–J2` 中心距从 255 收紧到 190 的提案离线总线长 **1180**、`detour-relaxed=0`、`ok=True`，各案锚点 UF 连通等价全 `True`。

### LW6-NUDGE + LW6-COMP2（commits `de5a61ab`、`825aa513`，合入 `cbd3dc6c`/`ddf11a13`）
- **LW6-NUDGE**（`agentadjusted.py` `_al_nudge_text_crossings` 第二阶段）：补上「一端固定在引脚尖端/旗锚点、另一端焊在同网铜线」的**引线穿字柔性避让**（固定锚点不动、顺引脚出脚方向 `u_out` 走 L0 后 L 拐角，自由端平移 ±5…±20；要求自由端不脱铜网、`segment_problems` 全过、锚点连通 UF 等价、全局穿字严格减少才采纳，≤20 段/独立 ≤0.8s/快照回滚）。离线实测 3 个 case 几何穿字对全部降为 **0**，线长仅 +2%～+3%，nudge 增量耗时 ≤0.25s。
- **LW6-COMP2**（`drawcompiler.py` 再 **净删 78 行**：`+18 / -96`）：
  - 删 `_try_island_variants` 中 `feedback is not None` 把 `checked.hard_violations` 全量重新判死的覆盖（-2 行）；
  - 删 `readability.soft_floor_violations`（S-11 交叉率 / S-09 折角 / S-21 文字间距）**整页软底拒图分支**及 `refusing` 拼接（净删 33 行；5 岛 `flyback_uc3845` 实测 `soft_floor_violations` 调用次数 **1 → 0**）；
  - 删 flyback feedback 多 pass 递归重搜索回路（净删 19 行）；
  - 把 `_build_path_first_variant` 与 `_build_service_group_variant` 两处绕开 LW2 过滤、把全量 `hard_violations` 交 `_gate_failure` 的 service 早退口收敛回 `single_module_gate_violations`（只硬拒 5 硬 kind）；
  - 从 `GATE_REFUSAL_KINDS` 移除软项 `KIND_REQUIRED_PIN_NOT_CONNECTED` 并删 `_gate_failure` 死分支。
  - 实测 fixture `draw compile` 候选数不降且**编译耗时下降约 40%–55%**（`ascii+t0` 5.23s→3.11s，`out+t3` 5.73s→2.41s，`ascii+t2a` 4.85s→2.50s）；故意错配负控 `ascii+t3` 仍 `rc=5, facts-missing` 硬拒（入口电气事实闸原封未动）。

## 2. 保留未动的硬底线（为什么敢删这些闸）
- 终闸只保留并实测通过的 5 类硬 kind：网表分区不一致（`netlist-partition-mismatch`）、NC 误接（`nc-pin-connected`）、导线穿本体（`wire-through-body`）、出图框/撞禁地（`out-of-page`）、违反用户锁（`user-lock-violated`）。
- 电路/库/脚号事实入口校验（`facts-missing`、`circuit-invalid`、library 缺失、器件无 LCSC 身份等）与 `net_name_problems` 网名事实检查保留——错配负控实测仍 1 秒级 `rc=5` 硬拒。
- 原生检查尺 `readability.py` / `drawlint.py` 一行未改；地/电源网依然一律用旗标（不拉全板地/电源母线、不拿网络标签冒充电源地网），内部信号线不具名标签（默认全铜线），标题栏禁地保留。

## 3. 真机原生 PNG 前后对比（均为立创原生渲染，已收入仓库 `images/`）

### DEV-02（CAN 隔离收发：J1 → U1 隔离 → U2 收发 → L1 共模电感 → J2 + 端接/TVS）

**对比组：早期直译但视觉不合格的稿（`P7`，`pageUuid=ae7ceecca1a03fa4`）** — 重载后 Protel2 43/14 虽全过，但 `C3/C4` 电容堵在 U1–U2 走廊，造成两个大 U 回环和 6 条穿字/叠字 `draw lint` ERROR：

![LW1 早期 DEV-02 大回环对照图](images/dev02_p7_before.png)

**中间稿（`P9`，`pageUuid=c932966cc6d93627`）** — LW4 减重后：大 U 回环消失，总线长 1525 → 1250，`detour-relaxed=0`，重载后 Protel2 全过、`draw lint` 0 ERROR/0 WARN；但当时把 `L1`/`R1` 参数值藏了、`J2` 地旗倒置在上：

![LW4 DEV-02 P9 原生图](images/dev02_p9_lw4.png)

**今晚最佳 DEV-02 推荐稿（`Schematic11` 下 `P14`，`pageUuid=7f2b02953860f950`）** — LW5 减重 + 责任绘图子代理 2 轮自纠：

![DEV-02 最佳推荐 P14 重载后原生图](images/dev02_p14_r4_best.png)

- **真机闭环证据（主代理亲自执行与核对，非转述子代理）**：
  - `closeReopenFromDisk`：`saved=true`、`closedVerified=true`（焦点工程与活动文档双 null）、`reloaded=true`、`matchesTarget=true`；
  - 重载后 Protel2 逐脚分区对拍：`checkedPinCount=43`、`expectedNetCount=14`、`peerMismatchCount=0`、`multiNetPinCount=0`、`missingFromNetlistCount=0`、`flagNameMismatchCount=0`（`3V3/5V_CAN/GND1/GND2` 全核），`allNegativeControlsCaught=true`（3 个负控全部抓到）；
  - 原版 `draw lint`：离线全量 `counts={ERROR:0, WARN:0, INFO:2}`、`skipped=[]`；活页 `counts={ERROR:0, WARN:0, INFO:2}`（2 条 INFO 仅为 `L8-flag-orientation` 对两面 90°/270° 横旗的提示性备注）；
  - 参考页零改动（`changedReferenceEsch2Files=[]`）、P10 SHA 精确、立创 PID 71540 在。原始回执存 `verified-receipts/dev02_p14_r4_best.*`。
- **主代理亲眼看图自审（逐块读得懂）**：`J27` 接口两信号短折线进 `U52`（数字隔离器）；`U52` 右侧 `INA/OUTB` 经短平行线（各 2 个小折角，无 U 环）进 `U53`（CAN 收发器）；`C74/C75` 3V3 去耦挂在左上电源旗与正地旗间，`C76/C77` 5V_CAN 去耦挂在收发器下方（电源旗朝上、地旗朝下）；`R94(10kΩ)` 下挂 S 脚斜率控制地；右侧 `L14` 共模电感 → 端子 `J28`，`R93(120Ω)` 与跳线 `JP10` 串联作总线端接（`TERM_MID` 仅 10 单位短接），TVS `D38`（朝下挂地）与 `D39`（水平带左向地旗）分别并在总线上，阻值感值型号参数均显示，无大回环。
- **仍存在的细微瑕疵（不虚报完美）**：`L14` 下方型号串 `ACT45B-510-2P-TL003` 与 `120Ω` 上下分层略紧凑（有白缝、不叠字，lint 0 违规，但看着偏紧）；`R93` 左端有两个相邻 T 接红点与短段，略显热闹；`U53` 左排电源/地脚夹在 TXD/RXD 间（SIT1050T 符号本身 pinout 决定），两面小旗为横向/竖排文字（`L8` INFO 提示），信号线以 2 折绕过；`J27` 顶部 `GND1` 有一面 180° 地旗；`D1–D2` 横向间距拉开（约 95 单位）但走线局部带一小段回勾。综合约 **65–70 分工程可用稿**（相比昨晚动辄 0 分拒图或大 U 回环已是质变）。

## 4. 新电路 DEV-01（USB-C 5V 电源保护）通用性验证

DEV-01 输入严格只用 `r00_spec/{circuit.json, presentation.json, profiles.json}`（14 器件 / 8 网：`VBUS/GND/5V_OUT/CC1/CC2/EN/PG/LED_A`），绘图子代理全程未读 `s2_r0` 其它校准/参考文件，由责任绘图子代理自己提座位。

### 4.1 首画页 `P13`（`pageUuid=922ce90683e3908e`，已重载验证）

![DEV-01 首画 P13 重载后原生图](images/dev01_p13_first_draw.png)

- **通过的硬项**：`closeReopenFromDisk` 四项全 true；重载后原版 Protel2 逐脚分区对拍 **43 脚 / 8 网全过（0 peer 偏差、0 多网脚、0 漏网、0 旗名错，`VBUS/5V_OUT/GND` 全核），3 负控全抓**；`cluster-flags` 半径 40 把 Type-C 外壳 4 个 EH 地脚并成 1 面旗；`LED_A` 为 25 单位一根直线。这证明轻量主链不是只对 DEV-02 过拟合，而是通用能落图、电气正确的。
- **未通过的项（诚实披露）**：原版 `draw lint` 有 **1 条 ERROR**（一根引脚引线穿过 `U51` 位号 13 单位；离线全量与活页均为 `ERROR=1`），另有视觉瑕疵：`EN` 绕了约 400 单位长矩形桥、`R1` 下拉挂在上方配倒悬地旗、右侧 `5V_OUT` 旗名与 `J26` 位号挤成 `5V_OUTJ26`、测试点孤悬远方、电阻值被首画代理关掉。因此 **`P13` 只作首画对照，DEV-01 的推荐成稿由下面 LW6 精修后的 `P16` 接任**。同时主代理用 `P13` 暴露出的引线穿字根因当晚做了 LW6-NUDGE（见 §1）。

### 4.2 最佳精修页 `P16`（`pageUuid=3d88501cd7d4bbb0`，LW6 引擎 + 责任绘图子代理提案，已过全部真机终验）

![DEV-01 最佳页 P16 重载后原生图](images/dev01_p16_lw6_verified.png)

**落图与超时根因实证（重要工程发现）**：该页提案来自 `DRAW-DEV01-R2` 责任绘图代理离线精修的 `proposal_r1.json`（`docs/verification/draw-lightweight-overnight/dev01-r2/proposal_r1.json`）。绘图代理首轮上真机时，`run_host_apply.py` **写死的内层 `draw apply timeout=420`** 在第 420 秒把正常进行中的落图强杀，留下只画了部分的 `P15`（`efa448d577f873ed`），并报「未验收」止损。主代理把同一脚本复制为本地辅助副本仅把内层超时放宽到 `640s`（外层 `lock-run bridge-real` 内执行），在**全新空白页**上跑同一提案——结果 **`draw apply` 实际耗时 `591.8s`，返回 `rc=0, ok=true, outcome='applied', guardsProblems=[]`**，14 个器件、45 根导线、26 面旗完整落上并通过计划自带 postconditions（活页网表+画布）核对后保存！这证明 **420s 超时才是半成品页的直接原因，不是电路画不出来**。

**主代理重载后终验（原版未改任何字符的 `run_host_post_reload.py`，回执 `post_ok`）**：
- 真关工程磁盘重载：`saved=true`、`closedVerified=true`（双 null）、`reloaded=true`、`matchesTarget=true`；
- 重载后 Protel2 逐脚对拍：`checkedPinCount=43`、`expectedNetCount=8`、`passed=true`、`peerMismatchCount=0`、`multiNetPinCount=0`、`missingFromNetlistCount=0`、`flagNameMismatchCount=0`（`flagNetsChecked=['5V_OUT','GND','VBUS']` 全核），`allNegativeControlsCaught=true`（3 负控全抓）；
- 原版 `draw lint`：**离线全量 `counts={ERROR:0, WARN:0, INFO:7}`、`skipped=[]`**，**活页 `counts={ERROR:0, WARN:0, INFO:7}`**（非 INFO 项为 0，`P13` 的 `'U51'` 穿位号字 ERROR 已消除；`INFO` 为 L8 旗角度类提示）；
- 参考页 `changedReferenceEsch2Files=[]`、P10 SHA 精确 `6528e89b…`、立创 PID 71540 在（2026-12-27 06:21:52 PowerShell 直读进程数 5、PID 存活 True）。原始回执存 `verified-receipts/dev01_p16_lw6_verified.*`。

**P13 → P16 改进对比**：

| 指标 | 首画 `P13`（`922ce90683e3908e`） | 精修 `P16`（`3d88501cd7d4bbb0`） |
| --- | --- | --- |
| 重载后 Protel2 逐脚对拍 | 43 脚/8 网全过（0 偏差） | **43 脚/8 网全过（0 偏差）** |
| 原版 `draw lint` 离线全量 | `ERROR=1`（引线穿 `U51` 位号） | **`ERROR=0, WARN=0`（`skipped=[]`）** |
| 原版 `draw lint` 活页 | `ERROR=1` | **`ERROR=0, WARN=0`** |
| 电阻值 `5.1kΩ/10kΩ/1kΩ` | 全部被隐藏 | **全部显示** |
| 总铜线长 / `EN` 线长（离线 layout 口径） | 1465 / 400 | **1380 / 245** |
| `draw apply` 完整落图 | 114.8s | **591.8s**（突破旧 420s 内层超时后完成） |

**主代理亲眼 PNG 自审（诚实打分，约 50–55 分，达到岳「先有 40–50 分能用的图」标准）**：
- **读得懂的部分**：`J32` Type-C 在左，外壳 EH 地脚与 GND 就近接地；`A5/B5`（CC1/CC2）两路平行线向右进 `U57` ESD 保护阵列，旁挂 `R100`/`R101` 两个 `5.1kΩ` 下拉；`D41`（`SMBJ5.0A`）竖挂 TVS 电源旗在上、地旗朝下很规整；中间 `U56`（负载开关）上接 `R102`（`10kΩ`）EN 上拉、下接 `R103`（`10kΩ`）PG 上拉；右侧 `J33` 4P 排针与 `J34` 2P 端子出 5V；右下 `R104(1kΩ)` + `LED8` + 地旗构成干净的竖直串联指示灯支路。整张无大 U 回环、无跨网短接。
- **仍不够漂亮的细节（不虚报）**：① `R100` 这颗下拉电阻本体落在了 CC1 与 CC2 两线之间，其下方小地旗离 CC2 线较近，与下方留距较大的 `R101` 不完全对称（离线提案设了坐标，实际导线在 CC 附近走线使视觉重心偏挤）；② `EN` 支路仍有一条跨在 `U56` 上方约 200 单位的长水平直连段（是一根平直长线而非大回环，但比理想长度偏长）；③ 最右 `J34` 旁 `5V_OUT` 旗名文字与 `J34` 位号紧贴在一起（看着像 `5V_OUTJ34`，因相碰面积低于 lint 阈值未报 ERROR，肉眼可见偏挤）；④ `U56` 右侧 pin 2 地旗离本体较近，局部有两个小地符号靠得较近。后续靠继续微调座位/提案即可改善，不需再动引擎硬规则。

## 5. 文档同步与轻量自检
- **每波同批原位同步文档**：`docs/draw-agent-assets.md`（`agent-adjusted` 直译、切边口径、碎线清理、三遍旗位、文字/引线平移、LW5 座位与 value 框口径）、`docs/draw.md`（`draw compile` 轻量 5 硬 kind、无搬线阶梯/无软底 feedback 拒图、局部切边口径，`## Preflight` 顺序与 claim 原句保留）、`docs/draw-agent-workflow.md`、`AGENTS.md` §0.2/§0.3/§0.6、两份 `boardwise`/`boardwise-draw` SKILL（`.agents` 与 `.kimi-code` 副本逐字节一致）均在各自批次同步。
- 新增实测脚位契约文档 `dev02-pin-facts.md`、`dev01-pin-facts.md`（均由引擎 `_al_transform_point` 算出并经真机落点对拍，满足 AGENTS §0.5 契约先实测后下发）。
- **唯一运行的 pytest 是 `tests/test_doc_claims.py` 秒级文档自检**：主仓当前 `122 passed, 1 skipped`（每次合并后均复跑通过）。未新增任何测试文件，未跑 L1/L2/L3/全量 pytest（遵守岳「走轻量化、测试矩阵不补」裁决）。

## 6. 残余风险、未做项与需要岳知道的坑（绝不隐瞒）
1. **旧测试与新轻量规则冲突（按岳不碰测试矩阵的要求未改未跑）**：`tests/test_534_soft_floor.py`、`tests/test_695_soft_floor_once.py` 等旧测试钉的是「多岛 `soft_floor` 拒图/阶梯重搜」旧行为，LW6-COMP2 已按岳减重指令把该拒图删除；旧断言若后续跑 L1/L2/L3 会红。**这需要岳裁定是授权删/改这批旧拒图断言，还是只保留轻量冒烟口径**。同理 LW1/LW4/LW5 删掉的部分过程拒图行为可能有其它旧用例钉住（今晚刻意没跑它们去找）。
2. **`draw compile` 自动编译链仍未打通多模块整页**：LW2/LW6 已让单模块 `draw compile` 减重提速且只硬拒 5 硬 kind，但 DEV-02 这类多模块页级输入在 `draw compile` 下仍 `rc=5`（卡在 `pagecompiler.py` / 模块内 `_flag_pins` 电源地旗物理落座搜索 `layout-unsat`，`pagecompiler.py` 不在今晚允许改的文件域内）。**目前真正能稳定出图的主链是 `draw plan --agent-proposal` → `draw apply`**，与 AGENTS §0.2 定位一致。
3. **局部修改 `edit plan --move` 对带旗附着线的移动拒绝**：多次真机尝试（SKILL 坑9）都因 v1 守卫报 `line carries non-group netflag attachment` 被拒，所以绘图代理的微调只能靠「整页新提案重新 `draw apply` 到新空白页」完成，局部移动块断点仍在（我们已修好底层 `Line` 假斜线障碍，但 v1 守卫拒重画线这条规则未动）。
4. **`draw apply` 落图耗时随 `test v4` 页数增长变长，辅助脚本写死 `timeout=420` 会误杀正常落图**：今晚早期 DEV-02 `draw apply` 约 40s，到 DEV-01 精修实测 **591.8s** 才完整落完（子进程 CPU 占用极低，耗时在逐条导线/旗标桥接 IPC 触发宿主全局网表重建/历史记录）。辅助脚本 `run_host_apply.py` 内层写死 `timeout=420`，导致两次在第 420 秒把仍在正常推进的落图强杀，留下半成品页 **`P15`（`pageUuid=efa448d577f873ed`，部分旗/线缺失）**。放宽到 640s 后同提案在新页 `P16` 一次完整 `applied` 并全绿验收。**`P15` 半成品页主代理遵守「不擅自删页」纪律原样保留**。今晚 `Schematic11` 下新建测试页清单如下（请岳明早直接打开 `P14` 与 `P16` 看最佳成果，其余测试页待岳点头后清理）：

| 页码（`Schematic11` 下） | `pageUuid` | 内容与状态 |
| --- | --- | --- |
| `P7` | `ae7ceecca1a03fa4` | 早期对照稿：Protel2 全过但有两个大 U 回环 + 6 lint ERROR |
| `P8` | `6e59b06dc6567350` | DEV-02 R2 第 1 轮中间稿 |
| `P9` | `c932966cc6d93627` | DEV-02 LW4 稿：Protel2 全过、lint 0/0，但 L1/R1 藏值、J2 地旗倒置 |
| `P10` | `b676274c930e028a` | DEV-02 LW5 稿：Protel2 全过、lint 0/0，全值可见（`L1` 型号字与 `120Ω` 偏挤） |
| `P11` | `5ff0c0bb59655008` | DEV-01 首画第 1 轮中间稿 |
| `P12` | `8ca0035c70114303` | DEV-02 R4 第 1 轮中间稿 |
| `P13` | `922ce90683e3908e` | DEV-01 首画稿：Protel2 全过，lint 1 条引线穿 `U51` 字 |
| **`P14`（推荐）** | **`7f2b02953860f950`** | **DEV-02 最佳：重载 Protel2 全过 + lint 0 ERROR/0 WARN，全值可见** |
| `P15` | `efa448d577f873ed` | **半成品废页**（`timeout=420` 中途强杀导致缺线缺旗，未重画未删除，留岳处置） |
| **`P16`（推荐）** | **`3d88501cd7d4bbb0`** | **DEV-01 最佳：重载 Protel2 全过 + lint 0 ERROR/0 WARN，全阻值显示** |

（`P1–P6` 是今晚之前已有测试页，我们一律未碰；参考工程 `Schematic2` 下的 `P10–P25` 页与此处页码数字重名但完全不同容器，参考页零改动。）
5. **`sch.doc.new` 偶发 `could not focus it` 与 `doc.list` 重开后枚举空窗**：后半段多次新建页时 `sch.doc.new` 返回 `CONNECTOR_ERROR: created page ... but could not focus it`（rc=1），但页实际已建好，随后 `doc.open`/`emptyCheck` 确认激活且空白，`draw plan` 正常。另外立创 V4.1.123 重开工程后短时间内 `doc.list` 会返回 `documents: []`、`schematics: []`（`sys.identity` 同时已正确返回 `activeDocument` 且 `consistent=true`），等几分钟后枚举自行恢复（57 条文档）；我们的 Phase 3 脚本死等 `doc.list` 含目标页导致前两次 R1 早退，稍后重跑原版脚本通过（未改生产 R1 逻辑）。
6. **模型文字框与宿主原生印字的残余差异**：`L1` 这类 `Name` 模板为 `={Manufacturer Part}` 的器件，宿主渲染长型号串（~100 单位宽），模型按 `value`（`51uH`）算文字框宽（~17 单位），所以模型 `soft:` 文字指标少不一定等于宿主字距宽（最终以原生 PNG 亲看和原版 `draw lint` 为准）。`_al_nudge_text_crossings` 避让的也是模型框；连线穿引脚本体出脚段的个别小折角/窄回勾仍需靠座位提案和原生 PNG 视觉自审把关。
7. **其它未动的同源小尾巴**：`moveblock.py` 内 `_point_on_runs`/`_internal_tee_points` 仍把 `WireSegment.points` 当连续点串判在线（本次白名单未放行 `moveblock.py`）；`patchpin.WireSegment` 新增 `flat_source` 字段参与 dataclass 相等比较（全仓仅 `patchpin.wire_segments` 构造，离线已核无构造冲突）。
8. **边界声明**：全程未 push 远端；未跑 L1/L2/L3/全量 pytest；未重启立创 GUI、未裸拉 `lceda-pro.exe`、未用 `sys.set_document_source` 灌源码、未改动任何参考页。

## 7. 给岳明早的下一步方案建议（供拍板）
1. **先定主链**：建议确认轻量 `agent-adjusted`（紧凑座位提案 → 5 硬 kind → 局部非拒图几何后处理 → 真机网表对拍 + 原生 PNG 视觉）为唯一整图初稿主链，把 `pagecompiler`/`draw compile` 多模块链要么按同一把 5 硬 kind 尺做一次彻底减重，要么明确归档不再双线维护。
2. **批量写入提速 + 修正默认超时（解决 `draw apply` 越画越慢）**：本次已实证 `draw apply` 在 DEV-01 精修上需要 **591.8s** 完成，而辅助脚本内层 `timeout=420` 把它腰斩成半成品 `P15`。建议把同一批无依赖导线合并成少量批量宿主动作（或落图期间暂停每步全量网表刷新、最后统一刷新一次），把数百秒降回几十秒；同时把 `draw apply` 默认超时/取消清理语义理顺（超时取消时不能在宿主侧留下无标记的半截页）。
3. **授权一批旧测试清理**：岳若认可新轻量路线，授权一个小批只清理/改写那些专钉「已删除的拒图阶梯/软底拒」的旧断言（不是加测试，是删掉过时拒图测试），让测试口径与新路线对齐。
4. **修局部修改最后一公里**：让 `edit plan --move` 在旗附着线上能平移整段而不触发 `netflag attachment` 拒重画（或明确「调整局部座位就走新提案整页重画」的产品口径）。
5. **清理测试现场（需岳点头后执行）**：今晚 `Schematic11` 下新建的测试页是 `P7–P16`（明细见 §6.4 表）。建议岳先打开 **`P14`（`7f2b02953860f950`，DEV-02 最佳）** 与 **`P16`（`3d88501cd7d4bbb0`，DEV-01 最佳）** 验收；确认后授权把 `P7–P13` 与半成品 `P15` 走正规删除/回收流程清掉（主代理今晚未删任何页），恢复 `test v4` 轻量状态。
