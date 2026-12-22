# 547：SmartMedicineBox 固件约束逻辑原理图（当前任务摘要与索引）

> **状态口径（截至原文最后快照，2026-11-07 用户暂停）**：547G 整体未完成，长期目标 **paused**；自动整页**未通过**（0 候选）。547G 是 `agent-adjusted` 辅助路线，与 `automatic` 分账，**不得用辅助成果关闭 547D/E/F 的自动整页缺口**。
>
> **整理前全文归档**：[整理前全文归档](../docs/archive/task-547-smart-medicine-box-history-2026-12.md)。本页是 2026-12-22 对原 1,154 行 append 流水的摘要与索引；逐批派单、交卷、复验读数、当时命令与哈希见归档。

## 1. 原始任务与硬约束

### 当初要做什么

- **任务**：岳要求以 `E:\SmartMedicineBox` 为输入，安排子代理实际画出原理图，检验当前绘制线，而不是再用既有 CH343/CH340 示例代替。
- **输入事实**：该目录是 STM32 固件/Android 工程，没有任何 EDA 原理图文件。原文结论：“输入因此是**固件约束驱动的逻辑重绘**，不是原板制造原理图还原，也不能据此做投板结论。”
- **只读与保密**：原目录及其 git 一律只读；不在其中生成文件；不把固件中的热点、云端或任何其他凭据复制到规格、日志、任务账或渲染图。
- **证据源与冲突**：`README.md`、`Smartbox.ioc`、`Core/Src`、`Core/Inc`、`MDK-ARM/code`；固件实际代码与 `.ioc` 不一致要记录、不静默任选——`Core/Src/main.c` 使用 HSI 作为 PLL 源，原文：“不得只凭 `.ioc` 的 HSE 字段画晶振”。
- **功能范围不可缩水**：原文点名 STM32G431RBT6、ST7789、MPU6050、AHT20、ESP-01S、无源蜂鸣器、LED1/2、KEY1–4、USART1、SWD；“BMP280 是可选件，必须标清可选身份”。
- **证据等级**：固件没有给出的供电来源、分立件参数和模块内部电路只能列 `assumed`，不冒充原板事实；优先使用诚实的模块边界，典型去耦/上拉/限流等假设须逐项登记。
- **两本账**：结果分 `automatic` / `agent-adjusted`；不得读取或复制参考页坐标；agent 负责功能分岛、信号流和阅读关系，解释器负责几何。

### 验收硬规则

- **547A 离线三关**：编译/可读性 `ok=True`；一次性独立逐脚脚本按生成电路核对候选分区并覆盖声明 NC；渲染后逐岛视觉自审对照 S-01…S-21，不能只看 lint。`ok=False` 只进 evidence，不进入下一批。
- **547B 真机规则（未开）**：只在派单逐字点名的 `test V4` 空页标定；保留 P38/P39 和 Board2 P1 用户参考页；`--profiles` 必须真机实测，不信占位；保存但未关闭重开只记 `saved_unverified`；受控人工微调记 `agent-adjusted`。
- **最终评价**：功能覆盖与证据诚实、自动分岛/几何、逐脚正确性、文字/旗标/成对支路、绕线交叉与整体可读性、真机落地与持久化边界分别评价；原文：“不能用机器全绿替代人的视觉验收。”
- **547G 辅助线边界**：辅助路线不豁免交付三关；“没有经过自动 `draw compile` 的对象不得写成‘自动编译 ok=True’”；不得以辅助候选关闭 547D/E；不得删电阻、并网、隐藏问题文字或用未标定符号落真机。Konnect 调研只借鉴分工，不移植 AGPL 代码。

## 2. 电路规模与最终口径

- **骨架**：30 件 / 31 网 / 5 NC / 8 岛。8 岛为 `mcu`、`wifi`、`lcd`、`imu`、`env`、`bmp280_optional`、`uart1`、`swd`；MCU 实际 **14 件**（原文早期“13 件”为主代理笔误，G3A/B 后统一按 14 件）。
- **547A 证据账**：observed = 全部 MCU 信号网的固件证据；assumed = 3V3 轨及来源、全部阻容值/上拉、按键接 3V3、LED 高有效、屏 CS 拉低、MPU AD0 接地、BMP280 CSB/SDO、USART1/SWD 排针、蜂鸣器直驱等；optional 仅 BMP280。原文记录 5 条固件/文档冲突：HSE 不画、KEY2 固件从未读、蜂鸣器 1200 Hz 非 2.7 kHz、BMP280 可缺省、LCD 软/硬 SPI 并存。
- **规格纠错**：G3C 新 circuit（对象 `94649475…`）只把 C3.1 从 3V3 改接 NRST、R1.1 从 3V3 改接 BOOT0（仍 assumed），30/31/5 与其它网不变；G4B live circuit 按真实库脚修正 U1 多组 VDD/VSS、U1.28 VREF+、NRST→7、BOOT0→61、J2.3V3→J2.8、LED 1=C/2=A、U4.CSB 等 11 处网成员；G4E0 最终映射 4 个通用排针模块边界（J1/U2/U3/U4，非原板制造脚序）。
- **KEY4 特别注意**：固件 NOPULL 且从未读取，是**未启用保留项**；保持 30 件/31 网/5 NC，不虚构已装电阻；S4 附近须保留“启用前需外加 10k 下拉”的可读注释。
- **最终权威输入（暂停快照）**：`final.circuit.json` 对象 `391667fb9bbf3c0e735db24a47845c0bc74f3f4932306dd5197cb20d2c85a846`；`smart_medicine_box.presentation.json` 对象 `18f900d5eea6aa3bb6732461ef691374651e6b893ff62153351f92b5d831d5d3`；`profiles.json` 18 份 / 122 条引脚记录；126/126 声明脚（121 网成员+5 NC）全部解析、0 unresolved；30 件均为在线选择（26 exact-MPN + 4 generic module boundary）。
- **真机页（原文最后记录）**：`test V4 / P41` uuid `037f5a63d7825dfe`，唯一 A2 sheet `93e5fa80765af875`、2338×1652；标题栏离线占位 `(939,0,2338,360)` 只是保守假设，不是实测；P40 `eb22558f9f36db43` 为探针标定页（13 器件+2 旗标），P38/P39/Board2 P1 保留未删；`E:\SmartMedicineBox` 全程只读。

## 3. 子批结果总表

### 一级批次

| 批次 | 主题 | 最终裁决（原文时点） | 详情位置 |
|---|---|---|---|
| `547` | 根任务：固件约束逻辑重绘（自动/辅助双轨） | 自动整页未通过；547G 辅助线离线整页/真机 apply 后整单暂停在持久化与四线复验前 | [归档](../docs/archive/task-547-smart-medicine-box-history-2026-12.md) |
| `547A` | 证据合同与离线候选 | 规格做全、图纸没画全：全页 compile exit 5（0 候选）、8 岛 7 岛 `ok=True`；WiFi 单岛主代理视觉判废，547B 不开 | [归档](../docs/archive/task-547-smart-medicine-box-history-2026-12.md) · `evidence/547/a/` |
| `547B` | 真机符号标定与三关（automatic） | **未开**：547A 全页无 `ok=True` 候选，原定待全页通过再派 | [归档](../docs/archive/task-547-smart-medicine-box-history-2026-12.md) |
| `547C1` | N≥3 重复 shunt 不短接 | 未修通：根因/复现已定位，三轮均无生产改动；strict xfail 保留（1 passed / 1 xfailed） | [归档](../docs/archive/task-547-smart-medicine-box-history-2026-12.md) · `tests/test_547_repeated_shunts.py` |
| `547C2` | 显式二件串联支路 | **未开**：只做了规划（默认关闭），没有实现 | [归档](../docs/archive/task-547-smart-medicine-box-history-2026-12.md) |
| `547D` | N≥3 支路联合几何 | **未修通 / 暂停待续**：生产零改动，auto 规格纠正后首拒变 LED2 穿 LCD_SDA 标签盒；xfail 未摘，自动整页仍 0 候选 | [归档](../docs/archive/task-547-smart-medicine-box-history-2026-12.md) · `evidence/547/d/` |
| `547E` | 自动线二件串联（默认关闭） | **未开**：只在 547G 规划中列为后续 | [归档](../docs/archive/task-547-smart-medicine-box-history-2026-12.md) |
| `547F` | module_plan 命名脚/编号同脚校验 | 主代理复验通过：生产仅 `drawapply.py`；独立变异 2 failed / 2 passed、cp 还原后通过；聚焦 197 passed / 1 strict xfailed（原文末段当时记为未提交，只属历史时点） | [归档](../docs/archive/task-547-smart-medicine-box-history-2026-12.md) · `tests/test_547_named_pin_plan.py` |
| `547S` | 支路共享网与关系点合同统一 | 主代理复验通过：三档排序 + 四个消费者统一；13 合同 + 73 邻域 → 87 passed / 1 strict xfailed；整页仍未通过 | [归档](../docs/archive/task-547-smart-medicine-box-history-2026-12.md) · `tests/test_547_shared_branch_nets.py` |
| `547G` | automatic / agent-adjusted 双轨的辅助线（G1–G4） | 整体未完成（用户暂停）：G1 接口通过/草稿判废；G2、G3 离线验收完成；G4 部分完成（apply/网表/视觉完成，持久化与四线未闭环） | [归档](../docs/archive/task-547-smart-medicine-box-history-2026-12.md) · 下表细分 |

### 547G 辅助线细分（原文实际出现的批次）

| 批次 | 主题 | 最终裁决（原文时点） | 详情位置 |
|---|---|---|---|
| `547G1` | WiFi 单岛接口盘点与辅助试绘合同 | 接口通过、草稿判废（语法 6 findings + 主代理视觉不通过）；G2 不需新增生产接口 | [归档](../docs/archive/task-547-smart-medicine-box-history-2026-12.md) · `evidence/547/g1/` |
| `547G2` | WiFi 单岛几何重做（agent-adjusted） | 离线单岛通过：机器三关全清 + 主代理离线视觉通过；`draw lint`/ChangePlan 阻塞，真机未做 | [归档](../docs/archive/task-547-smart-medicine-box-history-2026-12.md) · `evidence/547/g2/` |
| `547G3` | 30 件辅助整页（G3A–G3F 总） | G3 离线整页验收完成（agent-adjusted）；离线 `draw lint` 与真机未做 | [归档](../docs/archive/task-547-smart-medicine-box-history-2026-12.md) |
| `547G3A` | 整页集成合同与岛候选清单 | 接口可用、partial smoke 可用；自动六岛候选有旗标义务缺口，仅作待修几何来源 | [归档](../docs/archive/task-547-smart-medicine-box-history-2026-12.md) |
| `547G3B` | MCU 岛 agent-adjusted 几何首版 | 候选判废：输入规格自相矛盾（C3/R1 接错）；MCU 实为 14 件 | [归档](../docs/archive/task-547-smart-medicine-box-history-2026-12.md) |
| `547G3C` | NRST/BOOT0 规格纠错 | 复验通过：C3.1→NRST、R1.1→BOOT0；49/49；新 circuit `94649475…` | [归档](../docs/archive/task-547-smart-medicine-box-history-2026-12.md) |
| `547G3D` | MCU 的 NRST/BOOT0 重画 | 最终视觉通过（初轮文字回退后局部修正；geometry `f5e19416…`） | [归档](../docs/archive/task-547-smart-medicine-box-history-2026-12.md) |
| `547G3E` | 六个外围小岛受控修整 | 六岛离线视觉通过 | [归档](../docs/archive/task-547-smart-medicine-box-history-2026-12.md) |
| `547G3F` | 30 件整页组装与双层页面闸 | 离线整页通过：30/31/5、0 短路、102 只有导体脚、四负例有效；193 passed / 1 strict xfailed；离线 `draw lint` 未做 | [归档](../docs/archive/task-547-smart-medicine-box-history-2026-12.md) · `evidence/547/g3/page/` |
| `547G4` | 真机验收（G4A–G4G 总） | G4 部分完成：G4A–G4E4 收口、G4G apply 成功，但 `saved_unverified`、DRC 未过；整体随 547G 暂停 | [归档](../docs/archive/task-547-smart-medicine-box-history-2026-12.md) |
| `547G4A` | 真实器件与引脚映射清单 | 事实盘点可用：30 件=25 exact+4 模块边界+C2 缺；KEY4 未启用保留项；子代理 38 步超预算已披露 | [归档](../docs/archive/task-547-smart-medicine-box-history-2026-12.md) · `evidence/547/g4/facts/` |
| `547G4B` | live 电路与库引脚合同 | 复验通过：live circuit 30/31/5、100 脚解析、6 alias 负例有效；对象 `c0762e22…` | [归档](../docs/archive/task-547-smart-medicine-box-history-2026-12.md) · `evidence/547/g4/spec/` |
| `547G4C` | test V4 身份、在线选型与标定空页 | 部分完成：建 P40、完成部分在线选型（C2/J1/U2/U4）；U3 1x4 与 exact-MPN 复核未完成，转 G4D | [归档](../docs/archive/task-547-smart-medicine-box-history-2026-12.md) · `evidence/547/g4/live/select/` |
| `547G4D` | P40 真实 profiles 标定 | 标定通过：18 份 profile / 122 条引脚记录；25 exact-MPN 与 U3 在线复核完成；P40 留作探针页 | [归档](../docs/archive/task-547-smart-medicine-box-history-2026-12.md) · `evidence/547/g4/live/profiles/` |
| `547G4E0` | 最终 live 规格与真实 profile 绑定 | 复验通过：30/31/5、126/126 声明脚解析、0 unresolved；对象 `391667fb…`；26 exact+4 模块边界 | [归档](../docs/archive/task-547-smart-medicine-box-history-2026-12.md) · `evidence/547/g4/live/spec/` |
| `547G4E1` | 真实 profile 的 MCU 岛重排 | 首轮未通过：MCU hard=38，逐脚未跑通；自动编译仍 0 候选 | [归档](../docs/archive/task-547-smart-medicine-box-history-2026-12.md) · `evidence/547/g4/live/mcu/` |
| `547G4E1R` | MCU 供电汇流与信号走廊重排 | 仍未通过：MCU hard 38→19，剩 VSSA/BZ/R1/LED 局部冲突，逐脚未跑 | [归档](../docs/archive/task-547-smart-medicine-box-history-2026-12.md) · `evidence/547/g4/live/mcu_v2/` |
| `547G4E1R2` | MCU 剩余 19 条点修 | 仍未通过：MCU hard 19→10（四组局部）；子代理误写 v3 到 v2 后用 v2 脚本恢复 | [归档](../docs/archive/task-547-smart-medicine-box-history-2026-12.md) · `evidence/547/g4/live/mcu_v3/` |
| `547G4E1R3` | 独立执行者收口 MCU | 机器通过、视觉未签收：v4 hard=0、31 网/65 只导体脚、0 短路；D1/D2 位号压本体；披露 `rm -f` 纪律违规 | [归档](../docs/archive/task-547-smart-medicine-box-history-2026-12.md) · `evidence/547/g4/live/mcu_v4/` |
| `547G4E1V` | MCU v5 视觉复核 | 视觉通过：D1/D2 位号出本体等；v5 geometry `ca4a62f3…`；SVG footer 仍误写 v4 | [归档](../docs/archive/task-547-smart-medicine-box-history-2026-12.md) · `evidence/547/g4/visual/` |
| `547G4E2` | 真实 profile 的其余七岛重排 | 首轮未通过：七岛逐脚对，但 LCD/BMP/WiFi 有旗标硬错，多岛 S-11 交叉、WiFi S-21 | [归档](../docs/archive/task-547-smart-medicine-box-history-2026-12.md) · `evidence/547/g4/live/peripherals/` |
| `547G4E2R` | 外围旗标与交叉收口 | 仍未通过：LCD/IMU/UART/SWD 达标；ENV 文字、BMP S-11、WiFi 电气短接+23 hard | [归档](../docs/archive/task-547-smart-medicine-box-history-2026-12.md) · `evidence/547/g4/live/peripherals_v2/` |
| `547G4E2R2` | ENV/BMP/WiFi 最后收口 | 仍未整页：外围六岛达标；WiFi 剩 gnd_x 旧旗/EN-RST 标签/TXD/3V3 旗名互压 | [归档](../docs/archive/task-547-smart-medicine-box-history-2026-12.md) · `evidence/547/g4/live/peripherals_v3/` |
| `547G4E2R3` | WiFi 最后四处 | 机器通过、视觉待办：外围七岛 hard/grammar/floor=0、逐脚/NC 过；视觉在 V 批签收 | [归档](../docs/archive/task-547-smart-medicine-box-history-2026-12.md) · `evidence/547/g4/live/peripherals_v4/` |
| `547G4E2V` | 外围 v8 视觉复核 | 视觉通过：外围 v8（v5–v7 判废留证）；七岛机器与逐脚/NC/短路全过 | [归档](../docs/archive/task-547-smart-medicine-box-history-2026-12.md) · `evidence/547/g4/visual/` |
| `547G4E4` | 真实 profile 整页与 ChangePlan | 离线整页通过：A2、page.verdict=pass、30/31/5/0、ChangePlan 为 draw-module 30 件、四负例；197 passed / 1 strict xfailed；主代理视觉通过 | [归档](../docs/archive/task-547-smart-medicine-box-history-2026-12.md) · `evidence/547/g4/live/page/` |
| `547G4E4A` | test V4 的 A3 图幅可行性 | 未通过（接口不支持）：sheet 属性通道失败、读回仍 A4；发现在线 A3 模板；P41 已建未放器件 | [归档](../docs/archive/task-547-smart-medicine-box-history-2026-12.md) · `evidence/547/g4/live/sheet/` |
| `547G4E4B` | A3 模板放置探针 | A3 模板放置成功（实测 1655×1170）但排布形状无解；未通过，转 A2 | [归档](../docs/archive/task-547-smart-medicine-box-history-2026-12.md) · `evidence/547/g4/live/sheet-a3/` |
| `547G4E4C` | A2 模板替换（不删对象） | 成功替换为唯一 A2 sheet（2338×1652，`93e5fa80…`），仅图框无器件；未删对象 | [归档](../docs/archive/task-547-smart-medicine-box-history-2026-12.md) · `evidence/547/g4/live/sheet-a2/` |
| `547G4G` | P41 真实 apply 与机器三关 | apply 成功 + 宿主 netlist 30/31/5 0 短路 + 渲染/保存 `saved_unverified`；首次 `designator_taken` 拒绝后走页文档 pool（未 force）；DRC 0 error/200 warn 未通过；初始 lint 2E 转 G4G1 | [归档](../docs/archive/task-547-smart-medicine-box-history-2026-12.md) · `evidence/547/g4/live/apply/` |
| `547G4G1` | 两处 10k 值行受控修正 | 完成：两处 value 行移开导线；live lint 0E/0W/13I；宿主 netlist 30/30、31/31、5/5 NC、0 短路/0 问题；DRC 仍 0E/200 warn | [归档](../docs/archive/task-547-smart-medicine-box-history-2026-12.md) · `evidence/547/g4/live/apply-fix/` |
| `547G4G2` | 旗标竖直化与源计划同步 | 接口失败、按裁决保留：netflag 姿态接口不支持，12 条方向 INFO + 1 无结点交叉 INFO 保留（0E/0W/13I）；不伪造姿态 | [归档](../docs/archive/task-547-smart-medicine-box-history-2026-12.md) · `evidence/547/g4/live/finalize/` |
| `547G4G3` | 最终 value 文本正确同步（离线） | 离线同步完成（按暂停快照）：两处 value 坐标写回 `page.json` 并重算摘要；verdict=pass、30/31/5、0 短路；离线三检查器过 | [归档](../docs/archive/task-547-smart-medicine-box-history-2026-12.md) · `evidence/547/g4/live/finalize/` |

## 4. 当前停止状态与未闭环缺口

### 原文最后的停止状态（2026-11-07 用户暂停，历史快照）

547G 整体**未完成**，长期目标保持 **paused**；前文各批标题里的“当前”只作历史。自动线在 547 实测收口时已按预设停止线终止，547G 的辅助成果是另一本账，不改变以下事实：

- **已拿到并验收的**：547S 合同（复验通过）；547F 生产修复（复验通过）；547G1 接口问题已回答；547G2 WiFi 单岛离线三关 + 主代理视觉；547G3 30 件/31 网/5 NC/8 岛离线双层页面闸 + 独立逐脚/NC + 主代理逐岛视觉；547G4A 事实盘点、G4B live 合同、G4C/G4D P40 真实 profiles、G4E0 最终规格、G4E1V/G4E2V 视觉、G4E4 离线整页与 ChangePlan、G4G apply 与宿主 netlist。
- **未拿到或未通过的**：547A 全页 0 候选；547C1 未修通（strict xfail）；547D 未修通、暂停待续；547B/547C2/547E 未开；自动整页**未通过**，自动整页三关未过；G4G 首次 `designator_taken` 后改为页文档实时位号池才 apply 成功；G4G2 旗标竖直化接口失败，只保留 0E/0W/13I；**DRC 未通过**（0 error / 200 warn，`passed=false`）；保存仅 `saved_unverified`，不是 `saved_verified`；整单未签收。
- **回退基线**：547D 只能回到 547S 基线（`drawcompiler` sha256 `f6825e8a2924fafbfe5518fab549474f364d82238b79d13c3948920f014895ca`、`placement` sha256 `ec1182d746e5bef7dd21d251bad74761a97cfaea07fd1da3ae480f6b5557dc91`），失败不得把 547S 合同一并撤掉。

### 未闭环清单（恢复后按顺序）

1. **自动线（不可被 547G 关闭）**：先修 547D 的标签走廊/座位联合几何并让 547C1 strict xfail 恢复普通通过；再实现 547E 默认关闭的显式二件串联；最后重新从自动整页 30 件/31 网/5 NC 三关开始；全页出现 `ok=True` 前不开 547B 真机。
2. **547G 持久化**：岳手动关闭并重开 `test V4`（最好只留此窗口）；多窗口时 `persistence` 报 `WINDOW_UNSPECIFIED`，不得强行关编辑器。重开前后只读快照/比较 `boardwise persistence --out <before>.json` → 手动关闭重开 → `boardwise persistence --baseline <before>.json`；现有同形基线 `evidence/547/g4/live/apply-fix/persistence-baseline.json`。原文在暂停时明确“**现在不要执行**”。
3. **收尾四线**：完整四线（pytest / connector `npm test` + typecheck / dsh-plugin / rust）与卫生检查原文未运行；仅有 547F 聚焦 **197 passed / 1 strict xfailed**，不得据此称全绿。
4. **DRC 与 lint 分诊**：DRC 0 error/200 warn 已执行但 `passed=false`，栅格/库属性/浮空脚分诊，NC 与固件未用脚不是新增短路；live lint 0E/0W/13I 中 12 条是 90/270 旗标方向 INFO、1 条无结点交叉 INFO；netflag 姿态接口边界须如实披露，不伪造 0/180。
5. **最终复验与岳签字**：G3/G4 页面是固件约束的逻辑重绘（`observed`/`assumed`/`optional` 分账），不是 automatic、不是参考临摹、不能直接投板；KEY4 的未启用/NOPULL/外加 10k 注释与 4 个通用排针模块边界说明必须随图保留。

## 5. 下一步从哪查（接手路线）

- **先看结论**：本页顶部状态 + 第 4 节缺口。所有批次一句话裁决见第 3 节两张表，表中“归档”链接直达原文。
- **要动自动线**：读归档中 547S → 547D → 547E 规划 → 547F 段，再看当前 `tasks/draw-line.md` / `docs/draw.md` 的绘制裁决。相关跟踪测试：`tests/test_547_shared_branch_nets.py`（合同 13 条）、`tests/test_547_repeated_shunts.py`（547D 当前 strict xfail 的目标）、`tests/test_547_named_pin_plan.py`（547F 命名脚）。
- **证据落点**：旧读数在 `.tmp_547/`、`evidence/547/`（本地 ignored 产物，不随分支走）；路径只作定位，重跑前先核对当前代码与测试基线。
- **要接辅助线**：从归档 `547G 暂停快照` 一节读起，它在原文第 1083 行、归档靠后；先读“权威输入与页面/证据路径/剩余（恢复后）”。恢复前不要动真机，尤其不要执行手动关开页。证据是本地 ignored 产物，按行内代码路径查：`evidence/547/g4/live/page/page.json`、`page.svg`、`evidence/547/g4/live/apply/designator-map.json`、`evidence/547/g4/live/apply-fix/{lint-main.json,netlist-audit.json,drc-main.json,save-after.json,persistence-baseline.json}`、`evidence/547/g4/live/finalize/value-sync.json`。
- **不要误读**：547G3F/G4E4 的离线整页与 G4G 的真机 apply 都是 `agent-adjusted` 辅助线成果，不是 automatic 编译通过；`saved_unverified` 不是保存验证通过；`readability.ok=True` 不等于视觉通过。

## 6. 文档说明

- 整理前 `tasks/547_smart_medicine_box.md` 为 1,154 行原始目标、547C/G 各批 append 流水与暂停记录；2026-12-22 将历史全文移入 `docs/archive/task-547-smart-medicine-box-history-2026-12.md`，正文只保留当前摘要与索引。
- 归档保留原文逐字正文（含当时命令、测试计数、哈希与当时工作树/提交状态措辞）；这些只代表历史时点，本页不据此描述当前工作树或 HEAD。
- 原文的 `evidence/`、`outputs/`、`.tmp_` 路径均为本地 ignored 产物，用行内代码引用，不作 Markdown 链接；可跟踪的验证只认任务书、归档与测试文件。
