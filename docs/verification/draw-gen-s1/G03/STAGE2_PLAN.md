# STAGE2_PLAN — 阶段一之后立即开跑的 A/B 实战双绘建议（用真实失败驱动 G06–G11）

- 编制：`draw-gen-s1-g03`（G03 差距分析子代理），供主代理统筹 G04 SOP、G05 评测规程与阶段二派单参考。
- 核心主张：**不要把 G06→G07→G08→G09→G10→G11 当成必须全部做完才允许双绘的纸面瀑布**。总纲 §3.5:124 已明确「每正式题独立双绘，不要求先完成 C2/C3 全闭环才允许正式双绘」，阶段一 G01–G05 收口后应立即用 **2–3 道自造开发题**跑一次 **A/B 基线双绘**（每题 A 图、B 图各一个唯一责任绘图子代理），用真实首稿/失败数据决定 G06–G11 哪几项先做、哪几项合并、哪几个工具缺口值得按 §2.3 报批。
- 防污染铁律（总纲 §3.6:134-139）：
  1. 本计划 3 道题是**为开发调优自造的自然语言开放题**，刻意**不照搬 LDO/MCU/光耦/反激四道老题**（那四题按规则只作回归集）。
  2. 这三道题一经用于开发调试、提示词/SOP 改进或示例引用，立即登记进**开发集**（首次接触即入开发集；后续再拿来做提示词迭代验收也只能报开发/回归成绩）；**永不进入盲测集**。同源位号改名、网名替换、参数微调、并联支路等衍生题与原题同属一套，**严禁跨集分配**。
  3. 正式盲测题仍由岳后续挑选并提供，本阶段及开发轮**不消耗任何盲测额度**，也不把开发题成绩写成「陌生盲测泛化已通」。

## 1. 三道自造开发题设计（A/B 题面正文逐字相同）

选题覆盖三种不同的通用能力压力面，且均避开 LDO 线性稳压主链、MCU 最小系统、光耦隔离反馈、反激功率拓扑四种老题原型：

| 代号 | 自造开发题 | 非老题的电路族 | 重点压力测试的通用能力点 | 刻意排除的背题捷径 |
| --- | --- | --- | --- | --- |
| **DEV-01** | USB-C 5V 接口保护、CC 检测与受控电源分配 | 连接器 + 接口保护（ESD）+ 负载开关 + 成对下拉 + 指示 | 连接器多脚与屏蔽壳/未用脚处理；CC1/CC2 成对支路一致性（对称姿态/等节距/各自本地支路）；ESD 二极管方向与保护回路归属；负载开关 `EN` 与开漏 `PG` 上拉电阻的宿主归属；电源轨（`VBUS`/`5V_OUT`/`GND`）显式旗标与信号（`EN`/`PG`）标签边界；NC 与未提及脚分列 | 题面只给电气指标不指定型号 C 号、不指定岛名/位号布局/坐标；允许等价负载开关与 TVS 选型（登记依据） |
| **DEV-02** | 隔离 CAN 接口模块（数字隔离器 + CAN 收发器 + 共模扼流圈） | 数字隔离通信接口 + 隔离双电源域 + 耦合绕组器件 + 差分总线保护 | **隔离域硬约束**：两侧电源/地（如 `3V3`/`GND1` 与 `5V_CAN`/`GND2`）绝不共旗、不拉共铜、跨域地网不混接；自定义电源网名显式列入 `power`/`ground` 名单防被打成信号标签；数字隔离器输入输出侧方向与默认上电状态；共模扼流圈双绕组脚号核实（不同于普通二端件）；120Ω 终端跳线与 `STB`/`EN` 电阻策略；跨域边界与跨岛信号标签区别（隔离带两侧绝不用实线跨过去，而普通跨岛信号可用信号标签） | 不用光耦、不用变压器反激、不用 MCU 芯片本体（MCU 侧信号用端子排/排针引出），不指定隔离器具体 C 号 |
| **DEV-03** | I²C GPIO 扩展的按键采集与有源蜂鸣器驱动 | 数字外设扩展 + 开漏总线上拉 + 三极管低边驱动感性负载 | 纯自然语言推导出具体地址脚接法与上拉/开漏拓扑；I²C `SDA`/`SCL` 上拉与 `INT` 开漏上拉的归属与阻值常规假设；地址配置脚按题面指定二进制地址精确接 `GND`/电源、剩余地址脚按说明处理；NPN 驱动 5V 有源蜂鸣器的基极限流/下拉与**续流二极管极性**（阴极朝 5V 正端）；未用 GPIO 脚的 `NC` vs 上拉工程决策及依据登记；`SDA`/`SCL`/`INT` 跨岛信号标签（岛内无多余标签）；位号值全显不藏（S-21）与文字水平（S-20） | 不画 MCU（I²C 信号接对外连接器）、不背固定 8574 具体脚号——题面写功能约束，脚号必须由 Agent 按所选具体型号 datasheet 核实并在 01 冻结，等价型号允许 |

### 1.1 DEV-01 题面正文（A/B 逐字共用块）

```text
请设计一张完整的原理图：USB-C 5V 接口保护与电源分配单元。
1. 输入接口：1 个 USB-C 母座（可用 16 针简化电源型或完整 24 针型，须在选型表写明封装与未用脚处理），VBUS 输入 5V，设计目标输出电流不超过 1.5A。CC1 与 CC2 分别各经 1 只 5.1kΩ 电阻独立下拉至 GND（两只下拉为成对对称支路）。
2. 输入保护：VBUS 入口放置 TVS 或低电容 ESD 保护器件到 GND，并为 CC1/CC2 提供 ESD 保护（如用多路集成 ESD 阵列，注意其各通道脚号与接地脚）。
3. 受控配电：用 1 颗 5V 负载开关（带使能脚 EN 与开漏电源正常指示脚 PG 或等价状态脚；若所选型号无 PG，可用带 PG 的等价型号并说明，或用分压/指示等价方案但须登记）控制 VBUS 到 5V_OUT 的通断。EN 默认通过上拉电阻拉到 VBUS 使能（默认上电输出 5V），同时引到 2.54mm 排针 J2 的第 1 脚供外部拉低关断；PG（开漏）经上拉电阻接到 VBUS，并引到排针 J2 的第 2 脚。排针 J2 为 4 针：1 脚 EN、2 脚 PG、3 脚 5V_OUT、4 脚 GND。另设 1 个 2 位接线端子 J3 输出 5V_OUT（脚 1）与 GND（脚 2）作为主功率输出。
4. 指示与测试点：5V_OUT 经限流电阻驱动 1 只 LED 到 GND 作输出指示；VBUS 与 5V_OUT 各放 1 个测试点（TP）。
5. 电气纪律：GND 用接地旗标，5V 电源（VBUS、5V_OUT）用电源旗标，不得把电源/地打成网络标签，不拉全板电源母线；信号标签只用于跨功能岛的信号边界（如 EN、PG 若跨岛）。所有未使用或 datasheet 标明 NC 的引脚与「功能上未提及的引脚」严格区分，写明哪些脚打了非连接叉及其依据。
```

### 1.2 DEV-02 题面正文（A/B 逐字共用块）

```text
请设计一张完整的原理图：带数字隔离的 CAN 总线接口模块。
1. 功能与供电：模块包含两个电气隔离域——逻辑侧供电 3.3V（网络名 3V3，地网络名 GND1），总线侧供电 5V（网络名 5V_CAN，地网络名 GND2）。GND1 与 GND2 在任何情况下不得直接相连、不得共用接地旗标、不得合并到同一接地网络。隔离带两侧之间只允许信号穿过隔离器件本体，不允许铜导线跨接两侧地或电源。
2. 逻辑侧：用 3 位接线端子 J1 引入外部信号（脚 1 = CAN_TX、脚 2 = CAN_RX、脚 3 = GND1；注意逻辑地 GND1 也通过 J1.3 供外部参考）。在 J1 附近放置逻辑侧 3V3 对 GND1 的去耦电容。
3. 隔离器件：选用 1 颗双通道数字隔离器（通道方向须匹配：1 路从逻辑侧 TX 传向总线侧、1 路从总线侧 RX 传回逻辑侧，若所选型号两通道同向则须换用方向正确的型号并登记依据），两侧供电脚各自就近放 100nF 去耦电容分别到 GND1 与 GND2。隔离耐压目标不低于 2.5kVrms（写入器件选型依据，符号按库原生符号）。
4. 总线侧：选用 1 颗 5V 供电 CAN 收发器，TXD/RXD 接数字隔离器总线侧对应脚；若带 standby/enable 脚（如 STB 或 S），按 datasheet 通过电阻默认置于正常高速模式（写明上拉还是下拉及依据）。总线侧 5V_CAN 对 GND2 放去耦电容。
5. 总线接口与保护：CANH、CANL 经 1 只双绕组共模扼流圈（核实两组绕组各自进出脚号，不能接成旁路）后到 3 位接线端子 J2（脚 1 = CANH、脚 2 = CANL、脚 3 = GND2）。在共模扼流圈外侧（J2 侧）CANH 与 CANL 之间并 1 只 120Ω 终端电阻，串联 1 个 2 位跳线器（ jumper ）控制终端接入；CANH 对 GND2、CANL 对 GND2 各放 1 只合适的 TVS/双向保护器件（或一只等效双路 CAN TVS 阵列，核清脚号）。
6. 电气与图面纪律：3V3、5V_CAN 用电源旗标，GND1、GND2 各用自己的接地/地旗表示（若符号库只有统一 Ground 图形，必须把网络名明确绑定为 GND1/GND2 并保持两处旗标绝不用导线连起来）；所有电源和地网络一律用旗标，禁止用网络标签代替电源/地旗；跨功能分区的信号（如隔离前的逻辑信号与端子之间若跨岛）用信号标签。
```

> 注：DEV-02 题面第 6 条给「若符号库只有统一 Ground 图形……」的说明是为了防止宿主库 Ground 图形自动带固定网名 GND 时子代理无所适从——这一提醒**对 A、B 双方逐字相同**（不构成单方提示），且重点考的正是「自定义网名是否绑对、两个地网有没有被短接」。

### 1.3 DEV-03 题面正文（A/B 逐字共用块）

```text
请设计一张完整的原理图：基于 I²C GPIO 扩展器的按键采集与蜂鸣器驱动模块（板内不含 MCU，I²C 信号通过连接器外接）。
1. 核心器件：选用 1 颗 8 位 I²C GPIO 扩展器（要求带 3 个硬件地址选择脚 A0/A1/A2、16 个或 8 个可用 GPIO 中至少引出 P0–P3 作输入，且具备开漏中断输出 INT 或等效中断脚；推荐 PCF8574 类 8 位方案或功能等价的 16 位扩展器只用低 8 位，须在 01 写明所选具体型号、datasheet 依据与未用 GPIO 的处理方式）。供电为 3.3V（网络名 3V3），地网络名 GND。
2. I²C 接口与地址：对外 I²C 信号通过 4 位连接器 J1 引出（J1.1=3V3、J1.2=GND、J1.3=SCL、J1.4=SDA）。SCL 与 SDA 各经 4.7kΩ 上拉电阻接到 3V3。要求本模块 7 位 I²C 从地址的低三位 A2A1A0 固定为二进制 101（即 A2 接 3V3、A1 接 GND、A0 接 3V3——若所选芯片位序排列不同以芯片实际 A2/A1/A0 对应为准实现同一地址值，并在 01 写明换算）。
3. 按键输入：芯片的 P0、P1、P2、P3 各接 1 个按键到 GND（按键另一端接 GND；若所选芯片内部带上拉则直接用上拉并在 01 注明 datasheet 依据，若无内部上拉则各加 10kΩ 外部上拉到 3V3）。4 个按键用网络标签命名为 KEY1–KEY4（或就近标号）方便阅读。P4–P7（或更高位未用 GPIO）按 datasheet 允许的未用输入处理方式处理（如接上拉到 3V3 或按手册推荐方式，写进 explicit_nc 或 assumptions 并说明依据，严禁既不处理又谎称已确认）。
4. 中断与蜂鸣器驱动：芯片 INT 中断脚（开漏）经 4.7kΩ 上拉电阻接到 3V3，并引到 1 位测试点 TP_INT（或 2 针端子第 1 脚）。另用 1 只 NPN 三极管 Q1 驱动 1 个 5V 有源蜂鸣器（供电网络名 5V_BZ）：蜂鸣器正端接 5V_BZ、负端接 Q1 集电极，蜂鸣器两端并联 1 只续流二极管（阴极接 5V_BZ 正端侧，阳极接 Q1 集电极侧）；Q1 发射极接 GND，基极经 1kΩ 电阻接到扩展器的一路指定输出脚 P7（若 P7 已用作其他用途则明确改用 P4 并在 01 声明），基极对地接 10kΩ 下拉电阻确保上电默认关断。蜂鸣器驱动电源 5V_BZ 由独立 2 位电源输入端子 J2（脚 1 = 5V_BZ、脚 2 = GND）引入（与 3V3 逻辑侧共 GND，共地在图面只用 GND 旗标体现，不拉全板地线）。
5. 图面纪律：电源网（3V3、5V_BZ）与地网（GND）一律用旗标，禁网络标签；跨功能岛的信号（如按键信号若跨岛、蜂鸣器驱动信号）用信号标签，标签名清晰且贴在载体上。所有器件位号和值必须可见、文字水平，不藏字。
```

> DEV-03 说明：题面故意让蜂鸣器用独立 `5V_BZ` 电源网络但与 `3V3` 侧共 `GND`，考 Agent 是否理解「不同电源轨用不同电源旗、共同回流地用同一个 GND 网络（旗标可多处汇聚但不拉全板母线）」，同时考基极驱动输出脚选择是否与未用 GPIO 处理自洽（题面要求若 P7 被用则改 P4 并声明，避免题面内部自相矛盾导致死锁——同时 A/B 题面一字不差）。

## 2. A/B 公平双绘通用题面外壳与执行规程

每道题发给 A、B 两侧责任子代理的完整 prompt 由「**固定外壳（§2.1，两边逐字相同）** + **对应题目正文（§1.1/1.2/1.3 之一，两边逐字相同）** + **各自通道专属操作须知（§2.2，只写各自工具入口，不泄露对方中间结果）**」组成，并记录三部分的 SHA-256。

### 2.1 固定外壳模板（两边逐字相同，尖括号参数由主代理在开跑前统一填定并锁定）

```text
【角色与责任】你是本题唯一负责该张原理图的绘图子代理，从 01 需求提取与电气意图冻结、器件选型与脚号/极性核实，到 02 整图放置/连线/旗标标签/文字与看图自纠错，由你一个人负责到底并提交结果。禁止把图按功能岛拆给其他子代理拼画，禁止请求他人代画。审查者（03/C/D）只审不画，退回意见会交回你（同一责任主体）另存轮次修订，首稿不覆盖。
【题面类型】自然语言开放设计题。满足题面功能、电气应力、接口与约束前提下允许等价器件选型与合理参数取值，每处等价/替代必须写明 datasheet 参数或脚位依据并登记进 01 冻结意图。题面不附标准答案网表，禁止向用户索要现成网表。
【歧义与假设】供电电压/功率等级不明、隔离耐压/安规边界不清、接口协议/极性冲突、题面自相矛盾属于关键歧义：若影响正确性，输出 needs_user_decision 清单说明停问原因（本开发轮为保证不空跑，同时给出你倾向的默认假设并显式标 needs_user_decision，由组织者决定是否统一答复，同题 A/B 获得完全相同的组织者答复文本）；常规工程细节（如常规去耦容量）可作假设并写入 assumptions。
【01 冻结】正式落图前必须先写出 01 冻结意图文件（含期望 nets、explicit_nc、unmentioned 三分表、power/ground 名单、器件型号与脚号极性依据、功能分岛与读向），计算并记录其 SHA-256。冻结后禁止为了让图纸过审而偷偷修改期望表；若确发现 01 设计本身有错需改，另存新版本并写明理由，首轮原冻结件保留。
【预算与模型】本轮统一预算上限：模型步数 ≤ <STEP_BUDGET，建议 80> 步，墙钟时间 ≤ <TIME_BUDGET_MIN，建议 90> 分钟，工具调用次数如实记录；达到任一上限立即停止扩项并封存当前最佳候选与失败现场（不删除失败件）。模型型号与推理档位由评测组织者对 A/B 设为相同配置；如平台限制无法完全一致，由组织者在双方跑完后统一披露差异。
【交付底线与本轮授权】本轮目标是 C1 初稿「能画→画对→画好」的真实基线：真实可解析的立创工程（不是空页或只摆几个器件）、器件/功能/电气连接不缺大块。只有离线文件或离线预览而没有过三关的产物只能标「离线候选/未验收」。宿主写入、保存、关闭重载与原生导出是否由你本人执行，按你的通道专属须知执行；所有真机写必须遵守工程身份核对与串行纪律。
【封存】每轮开始前确认输出目录为新的轮次目录（如 r00、r01…）。r00 首稿以及过程中的拒答、超时、编译拒绝件在送审前先原样封存（生成文件清单与 SHA-256 清单 + 预算/耗时/步数读数），后续修订绝不覆盖 r00。
【自审纪律】机器检查绿灯不等于视觉通过。必须区分：①格式/自审闸读数；②对 01 冻结期望表（或重载后 Protel2）的逐脚连通读数（显式 NC 与未提及脚分开统计，附错网负控结果）；③原生渲染图逐岛视觉结论（说明这是什么岛、怎么接、与冻结意图对不对得上）。缺哪关写哪关「未验收」。
```

### 2.2 两侧通道专属须知要点（由主代理/Integrator 按现行文档填写，A/B 预算等价）

- **A 侧（boardwise Agent）专属须知**：
  - 只准使用 boardwise 现有受守卫工具、官方 `lceda-pro` 校验工具与立创宿主已存在的官方 API 通道（路径 b 为主，局部修图走 `agent-adjusted`；`.eprj3` 骨架初始化走更正后的真实 `createProject` 流程）；**严禁调用 `easyedatool` 的任何命令或读取它的任何输出/文档/TOML/工程**作为底稿、布局或网表来源。
  - 今日首轮建议主走路径 b（G03 `REPORT.md` §6.2 九步）；离线 `.eprj3` 后处理可复用 `draw eprj3` 四子命令，但 `audit-page` 的两处已知 ⑦ 口径按 G03 报告绕行与披露，不得因它的假 `outside-sheet` 去改好图纸。
  - A 侧天然拥有显式 `core`/`PresentationSpec` 分岛表达能力，用它属于 A 侧正常工具用法，不算「人工干预」。
- **B 侧（参考流程 Agent）专属须知（直接吸收 G01 `B_SIDE_PLAYBOOK.md`，由 G01 手册精简成通用版给 B，**不给 A**）**：
  - 只准在 B 侧独立目录 `<B_ROOT>` 下按参考 `pages` 流程画：`gen design.toml --out <B_ROOT>/proj/rNN/<工程名> --no-pour --layout pages`（首建干净整图），`--schematic-only` 只在纯改值等窄场景另存轮次使用且**绝不与 `--no-pour` 同传**；严禁 `build.py` 排版（有共线短接 bug）、严禁 `serve`/`route`/`pour --write`/`fab`/`lib pull`/`lib link`/`lib status --fetch`。
  - 环境 `EASYEDATOOL_LIB` 指向 `<B_ROOT>/lib` 隔离副本（防 `index.sqlite` 更新污染原始库，防配置找不到回落全局库）。写进 TOML 的每个 `lcsc` 必须先核对该 C 号已存在于隔离库盘点表内，从源头杜绝 `gen` 缺库触发联网拉取。
  - **离线库赛前准备（由评测组织者/主代理在赛前完成，画图子代理不联网）**：主代理须在首轮双绘前向岳确认备库方式——①若允许一次性联网备库：按 R4b 纪律只按**单个公开 C 编号或单个 MPN** 拉取公共标准器件（阻容感、TVS、负载开关、数字隔离器、CAN 收发器、GPIO 扩展器、连接器、三极管、二极管等通用料），**绝不把整道题的器件组合清单、网名或工程名打包发送**；备库完成后隔离库封存哈希，双绘运行期双方全程断网规则运行；②若不允许任何联网：只能使用本机已有的离线库快照/官方库缓存，赛前把「可用器件池清单」同时公开给 A 和 B（注意：给双方看「离线有哪些通用器件可选」属于赛前公共环境信息，但必须保证 A、B 看到的信息等价，且不能给 A 看参考侧整理的拓扑接法规则 `[hookup]` 答案）。这一点请主代理在 STAGE2 开跑前向岳明示并选定。
  - **B 侧 stock 与改库对照纪律**：正式 B 主对照臂**默认 stock 不改库符号 `designator`**（暴露参考工具真实原生表现，G01 `REPORT.md:249` 建议）。如果主代理/岳想看「修正 B 库元数据后 B 能画多好」的上限，可**另设 `B-dq` 副臂**（在自己的隔离库副本改 `designator`，在 `interventions` 里显式记改了几个符号、原值→现值，单独编号、单独分母报告），绝不拿改库后的 B 成绩去替代或冒充 stock B 首稿，也绝不改动 `D:/dsh` 下的原始库。

### 2.3 A/B 信息隔离与防互喂硬边界

| 侧别 | 允许读取 | 严禁读取（物理隔离 + 任务书黑名单 + 运行后日志审计） | 独立工作目录 |
| --- | --- | --- | --- |
| **A 侧责任子代理** | 共同题面（§2.1+§1.x）与公开离线器件池说明；`boardwise` 现行 SOP（`AGENTS.md`、`boardwise`/`boardwise-draw` SKILL、`docs/draw.md`、`docs/draw-agent-assets.md`、`docs/schematic-style-spec.md`）、主代理发布的 G04 通用绘图 SOP（G04 必须脱去任何 B 侧具体答案）；A 自己的历史轮次产物与拒因（仅限本图同责修订） | `D:/dsh/pcbclitool-re/**`（参考项目全部源码/二进制/文档/examples/TOML）；`easyedatool` 任何可执行文件；`.tmp_ref_calib/**`（丙校准 TOML/日志）；`docs/verification/ref-calib-1226/**`（丙校准报告与 metrics 答案）；`docs/verification/draw-gen-s1/G01/**`（含 B 侧手册与参考拆解中的例子）；B 侧 `<B_ROOT>` 全部文件；岳封存的原工程/参考原理图；`evidence/**/reference/**` 等历史参考答案工程目录；G03 `gap_matrix.json`/`REPORT.md` 中涉及参考 TOML 具体接法的段落**也建议在 G04 吸收后不对 A 绘图子代理直接派发 G03 报告原文**，A 只拿 G04 通用 SOP | `E:/boardwise/.tmp_wt/draw-a-s2-<题号>/`（或 `E:/boardwise/.tmp_s2/<题号>/a/`），与主仓 `src/` 隔离（A 禁改 `src/`） |
| **B 侧责任子代理** | 共同题面（与 A 逐字相同）；G01 `B_SIDE_PLAYBOOK.md` 及参考工具自身 `SKILL.md`/`references/design-format.md`/`commands.md` 等参考原生文档（但按 B 手册规则不读与当前题无关的其他历史答案 TOML）；B 的隔离库 `<B_ROOT>/lib`；B 自己的历史轮次产物 | `E:/boardwise/src/**`（boardwise 实现源码，防 B 偷看 A 内部算法后手工模仿坐标格式）；A 侧工作目录全部文件；A 的 `design-intent`/`CircuitSpec`/`PresentationSpec`/LayoutPlan/编译拒因；A 的三关报告；岳封存的参考原工程目录（开放题本就无参考原件） | `<B_ROOT> = E:/boardwise/.tmp_s2/<题号>/b/`（工程 `--out` 永远指向 `<B_ROOT>/proj/rNN/...` 空目录，绝不指向任何已有真实工程或 A 目录） |
| **03 / C / D 审查子代理** | 按角色最小输入（见 §4）：中立题面、公开器件 datasheet/库信息、双方封存产物导出的 Protel2 与原生 PNG、读图与验收规则；**先看产物写判读，再对实现者报告** | 任何一方的内部推理过程/聊天记录；对方审查者的未封存结论（C 与 D 先各自独立封存再互看）；修改画布的任何工具权限（审查者会话只给只读文件/图像工具） | 各自全新上下文会话，独立 `stages/03-review/` 或 C/D 目录 |
| **主代理** | 统筹、派单、核 diff 与证据、资源与真机串行调度、组织 C/D、独立验收 | **禁止亲自代画、替任一侧改坐标/改网表/代写规格后冒充该侧自主首稿**；若给了一侧题面外纠错提示，必须记该侧 `interventions +1`（主提示/代做级别高则本轮不计入首次独立成图分子，只入分母与修订记录） | 不写进 A/B 工作目录，只写总控台账目录 |

> **跨 run 防污染**：若 DEV-01/02/03 在不同日期先后跑多轮，跑后一轮的 A 子代理**默认开全新上下文**（只给共同题面与 G04 最新通用 SOP，不把上一题的具体电路拓扑/选型表喂给它）；只有「同一道题的同一责任子代理返工修订」才允许延续该图自己的上一轮上下文（同责修订会话），这符合总纲 §4.1「同一张图同一责任主体延续，不同题保持独立上下文」。

## 3. 预计需要的宿主／真机操作清单（精确到项目名与动作，供向岳申请或按已授权范围执行）

### 3.0 开真机前的安全前置（必读）

1. **桌面现场事实**：岳原来 5 个立创进程（PID `7204,12820,36304,37816,48884`，2026-12-22 23:06 启动，最后 watch 工程 `E:/LC Project/test V4`）已于 **2026-12-26 12:19:58** 在 G02 官方 CLI 探针窗口内退出（G02 `REPORT.md §0.1` 已建议上报岳）。**主代理在 STAGE2 真机环节开跑前必须先向岳报告并确认当前立创客户端状态**（是岳已重开、还是仍关闭；是否有未保存恢复提示），严禁子代理擅自拉起 GUI、重启窗口或替岳处理工程恢复弹窗。
2. **真机三把锁缺一不可**：①任务书逐字点名目标工程名 + 任务 `allow_bridge=true` + `swarm_task.py lock-run --name bridge-real` 全局串行锁；②bridge 写还须目标在 daemon 启动时读入的 `BOARDWISE_WRITE_PROJECTS` 白名单内（默认只含 `test v4`，规范化忽略大小写与前导 `/`）；③R1–R3（先 `doc.list`/`sys.identity` 核工程名、`projectUuid`、`pageUuid`，`doc.list` 工程名与任务书逐字核对一致才写，目标缺失停下问）。
3. **禁地永不触碰**：`毕设FOC驱动板`、`CH340G.eprj2`、`ROBOT ctrl FOC.eprj2` 及岳一切真实工程；`test`/`test2` 是老版本 V3 工程不作默认目标（须显式放行才可用，不建议 STAGE2 用）。严禁对岳正在编辑的窗口抢焦点、切页或关工程。
4. **环境净化（本批新增硬步骤）**：任何调用 `lceda-pro.exe` 或 `boardwise lceda` 的父 shell / Python 进程，**先移除 `ELECTRON_RUN_AS_NODE` 与 `LCEDA_RUN_AS_NODE` 两个环境变量**（PowerShell：`Remove-Item Env:ELECTRON_RUN_AS_NODE -ErrorAction SilentlyContinue; Remove-Item Env:LCEDA_RUN_AS_NODE -ErrorAction SilentlyContinue`），再启动子进程。完整性须为 **Medium**（`whoami /groups` 见 `S-1-16-8192`），官方 exe 只用安装路径（如 `D:\lceda-pro\lceda-pro.exe`，G02 核实 4.1.123），**绝不用 `E:\boardwise` 树内 Low 标签 exe 副本**。

### 3.1 目标工程隔离方案（向岳申请时二选一，强烈推荐选项 I）

双绘常踩的一个隐蔽电气坑是：**立创的 Protel2 / `sch.netlist` 是工程级网表，同一工程里不同原理图页的同名网络（如两个页都画 `GND`、`3V3`、`5V`）在宿主电气模型里会并成同一个网络，位号池也是全工程共享的（`draw.md:55`）**。如果在 `test v4` 里同时开 A 的页和 B 的页、或者同时画 DEV-01 和 DEV-03，虽然比对脚本「按本页 Unique ID 过滤」能筛出本页引脚，但**跨页同名网可能把别页异常并联或自动命名/位号重编号搅进来**，破坏 A/B 独立性。

| 方案 | 目标项目名与磁盘位置 | 隔离优点 | 需要岳批准／预配置的事项 |
| --- | --- | --- | --- |
| **选项 I（推荐）**：每题 A、B 各用**独立的新建 `.eprj3` 测试工程** | 宿主本地工程根目录下（如 `E:/LC Project/` 或岳指定专用测试根目录）各建独立工程，工程名精确点名：例如 DEV-01 A = `draw_s2_d01_a`、DEV-01 B = `draw_s2_d01_b`；DEV-02 A/B = `draw_s2_d02_a`/`draw_s2_d02_b`；DEV-03 A/B = `draw_s2_d03_a`/`draw_s2_d03_b`（B 侧若由 `easyedatool gen` 直接生成文件夹工程，则由真机执行环节部署/复制到岳批准的独立本地目录并以独立文件夹名打开，部署前记录源目录 SHA-256） | 每个工程只有一张图、一套独立 `projectUuid`/位号池/网络命名空间，无跨题同名 `GND` 并联、无跨页保存重编号互踩，最符合 A/B 独立目录与工程隔离（总纲 `:118`） | ①岳批准上述 6 个精确测试工程名及存放根目录；②A 侧若通过 bridge `draw apply`/`bridge call` 写入这些工程：须在 bridge daemon **启动前**设置 `BOARDWISE_WRITE_PROJECTS` 包含上述精确名称（daemon 只在启动时读一次，`draw.md:61`），重启 daemon 须由主代理确认不影响岳当前连接（若岳正用 bridge，改用新 daemon 端口或走官方 CLI session `invoke` 通道由岳定夺）；③官方 `createProject` 的 `fileFormat='EPRJ3'` 须客户端处于半离线/全离线模式（`api-types.d.ts:2212`），若岳客户端处于全在线云模式需先请岳确认模式或改用本地导入方式 |
| **选项 II（备选，复用已授权 V4 `test v4`）** | 工程名逐字 `test v4`（`doc.list` 显示可能带前导 `/` 或大小写 `test V4`，按规范化白名单与 `doc.list` 实读核对） | 已在 daemon 默认写白名单内，无需改 `BOARDWISE_WRITE_PROJECTS` | **必须严格串行**：任一时刻全工程内只存在一题一侧的一张受测原理图页（或一次只激活/验收一个页，且验收完封存 Protel2 后，经岳授权用 `doc.delete_page`（`risk=create` 须 `confirm:true`）清理本批自建页再画下一题/另一侧，绝不删 `test v4` 原有任何页）；必须确认 `test v4` 原工程已有器件的位号池与网络（保存重编号会把本批 `R1` 等改成全工程未占用位号，必须用 UniqueId+坐标/rotation/mirror 重映射）；若 `test v4` 原有页已有同名信号网，Protel2 工程级网表合并需额外仔细，故只作岳不批新工程时的退路 |

### 3.2 真机执行动作清单（全部串行，由锁内单一执行者操作，绘图子代理不并发抢宿主）

| 步骤 | 精确动作与命令／API | 目标与判据 | 责任与锁 |
| --- | --- | --- | --- |
| H0 进程与身份只读核查 | `Get-Process lceda-pro -ErrorAction SilentlyContinue（输出 Id 与 StartTime）`；确认官方 exe 路径与版本；父 shell 清 `ELECTRON_RUN_AS_NODE`/`LCEDA_RUN_AS_NODE`；走 bridge 则 `boardwise bridge status` 与 bridge 动作 `doc.list`、`sys.identity` | 记录当前宿主 PID 列表（与开跑前基线对照，异常退出立即停并上报，绝不自行重启或 `taskkill` 其他进程）；bridge daemon 的写白名单包含目标工程名 | 真机执行者，先拿 `bridge-real` 锁（只读核查也不并发） |
| H1 空白工程／页骨架就绪（G08） | 选项 I：在已存在的官方 CLI 编辑器 session 中经 `lceda-pro.exe invoke --session <sid> --code <固定脚本>` 调 `eda.dmt_Project.createProject({projectFriendlyName: <点名工程名>, fileFormat: 'EPRJ3', ...})` → `eda.dmt_Schematic.createSchematic()` → `createSchematicPage(schematicUuid)` → `await eda.dmt_Project.waitForReady()`（或 `doc.list` 回读）；若用 bridge `sch.doc.new` 须 `params:{name, confirm:true}`（risk=create）。B 侧离线 `gen` 产物则由宿主打开该 `.eprj3` 文件夹工程 | 回读 `projectUuid`、原理图 `schematicUuid`、目标页 `pageUuid` 与 sheet `Width`/`Height`（real Width/Height，不默认 A4）并落盘；核对页内零残留器件/导线（census=0 或全新页证明）；`projectUuid` 与后续所有读写绑定 | 主代理事先在任务书点名授权的具体工程名；`createProject` 属新建本地隔离工程，绝不 open 其他已有工程 |
| H2 A 侧落图写入（路径 b 主） | 锁内依次跑：`boardwise draw preflight ...`（只读）→ `draw compile ... --preflight <pre.json>` → `draw plan ... --preflight <pre.json> --page <pageUuid>` → `boardwise draw apply <plan.json> --page <pageUuid>`（或任务授权的单页参数）；局部修图用 `draw move-propose` → `edit plan --move` → `edit preview` / `edit apply`；获批局部补缺才用 `bridge call --action sch.place_*`（写前 `doc.list` 核对） | `preflight ok=true`；`compile` 看候选与 `delivery`；`apply` 无 ERROR 阻断、逐件 pin `dx/dy` 通过、netlist/canvas 回验通过；失败保留 before/after 回执，不重放已成功步骤（先回读前缀，SKILL §5C.6） | 任务书 `allow_bridge=true` + `lock-run --name bridge-real`；目标工程 `projectUuid` 逐字核对 |
| H3 保存与关闭从磁盘重载（G10，A/B 都要做） | ①保存：`sch.doc.save`（或宿主保存）确认应答 `saved === true`（`saved_unverified` 不算完成）；②**关闭该测试工程**（不是只 `doc.open` 切 tab）：确认磁盘工程文件更新时间已刷新，先把当前磁盘版本拷到带时间戳的本地备份目录并写 SHA-256 清单（容器放本地 `.tmp_s2/...` 备份目录，**不入 git**）；③从磁盘重新打开该工程（官方 `invoke` 打开该精确路径，或宿主打开刚保存工程）→ 核 `dmt_Project.getCurrentProjectInfo().uuid === projectUuid` 与页 `uuid === pageUuid`；④激活目标页并轮询 `getCurrentDocumentInfo().uuid === pageUuid` 一致，再等 **约 1.2s**（坑 23 防 `getExportDocumentFile` 挂死） | 重载后真实从磁盘加载（不是内存缓存视图）；`projectUuid`/页 uuid 与 H1 一致；未做到关闭重载只能记 `saved_unverified` 与「未验收」，不得写持久化通过 | 真机执行者独占该测试工程窗口（确认无人在该窗口手改，B 手册人机互斥同理）；`bridge-real` 锁 |
| H4 Gate 2 Protel2 逐脚对拍 + 负控 | 通道任选其一（均须父 env 干净）：①`boardwise lceda netlist --cli D:/lceda-pro/lceda-pro.exe --session <sid> --project <projectUuid> --page <pageUuid>`（只读焦点页，H3④ 已激活目标页）；②bridge `sch.netlist`（type `Protel2`）或 `eda.sch_ManufactureData.getNetlistFile("s2_netlist", "Protel2")`（大字符串多次切片读 `.text()` 防截断） | 解析 Protel2 器件段与网络段，按本页 Unique ID / 组件 `UniqueId` 过滤；若保存后位号被宿主重编号，按坐标+rotation+mirror 建映射并用组件 `UniqueId` 交叉确认一一对应。对各自 **01 冻结期望电气表**判：期望网成员集合 100% 精确相等、显式 NC 不在多脚网、未提及脚未混入非预期网、0 脚跨多网、0 意外多脚自动名网、业务位号集相等。**每轮跑 2 项错网负控**（改 1 个期望网成员到别网 + 删 1 个期望成员）必须先判 FAIL，恢复原表 PASS | 对拍脚本只读生产输出，脚本本身放可跟踪的 `scripts/` 或用现成核对工具（不另造引擎） |
| H5 格式与机器闸（Gate 1 分栏） | ①`lceda-pro.exe format validate --file <abs_page.esch2> --json`（父 env 已清 `ELECTRON_RUN_AS_NODE`，PowerShell `Start-Process` 文件重定向 stdout 到 `.json` 再读 JSON；若宿主重序列化把 `.esch2` 拆开/放目录，确认对目标页实际文件路径校验）；②原生 DRC：`boardwise lceda drc`（显式 `--cli`、`--session`、`--project`、`--page`）或宿主 `sch_Drc.check(true,false,true)`；③`boardwise draw lint`（给齐 `--netlist`/`--render`/`--bodies` 或 live 输入，读 `skipped`） | `format validate` 目标 `ok=true, error=0, warning=0`（若只有 `REF_UNVERIFIABLE` info 按手册单列可接受；若出现 `COMPANION_MISSING` 记 `warning=1` 如实报未达严格 0W）；DRC 报出真实 error/warn/hint 数（`lceda` exit 0 ≠ clean，不拿 exit 0 充 clean）；`draw lint` 只有 `skipped=[]` 才准写 `0E/0W/0I` | 只读检查，可紧接 H4 在同一 `bridge-real` 串行窗口内做完 |
| H6 Gate 3 原生渲染导出 | bridge `export.render`（`params:{format:'png', pageUuid:<uuid>, ...}`，底层 `getExportDocumentFile`）或官方 `boardwise lceda render`（先核 focus）或 `eda.sch_ManufactureData.getExportDocumentFile(...)`；返回 zip 时按页解出对应页 PNG | 每张原理图得到宿主原生文档渲染 PNG（整页）+ 关键局部放大图；**严禁**用 `export.screenshot`/`getCurrentRenderedAreaImage` 缓存帧充当验收图 | 与 H3–H5 同一串行窗口完成；导出后立即与当轮 SHA 清单一并封存 |

> **开放题 Gate 2 与 C 审的分工（重要，别混淆）**：DEV-01/02/03 是自然语言开放题，A、B 选型可能不同且都合理，因此 **H4 的「逐脚对拍基准」是各方自己 01 冻结的期望电气表**（检验「你画出来的线是不是你想画的」——忠实度），而 **C 独立审查才是检验「你想画的东西是否满足共同题面」**（需求覆盖、等价选型合理性、拓扑电气正确性、NC 与隔离安全）。两轮基准都不能省，也不能拿 B 的网表当 A 的标准答案互相比对判死（那是互喂且违反开放题等价规则，总纲 `:108`）。

## 4. 首稿封存、C/D 独审与指标台账口径（对接 G05）

1. **先封存再评审**：双方 `r00` 目录（含 `design-intent` 及 SHA-256、输入/输出清单 SHA-256、拒答/超时/编译失败件、耗时与步数读数、H4 Protel2、H5 报告、H6 原生 PNG）先整体快照封存。首稿此后只读；退回修订写到 `r01`、`r02` 新目录。
2. **03/C/D 全新上下文、只审不画、盲读在前**：
   - **03（交付前技术复算，可选并入 C 前）**：只拿中立源（本题为共同题面）、冻结意图、产物路径与可复算命令；先独立复算 H4/H5 并**做 1–2 项错网变异验证对拍脚本能 FAIL**（总纲/SKILL §5B：不以两条读数一致当通过，必须能证伪），写 `acceptance.json`，执行者只能写 `submitted`。
   - **D（独立视觉审查）**：只拿 `docs/schematic-style-spec.md`（S-01…S-22、P7 拒收清单）与双方原生 PNG（建议由主代理把文件改名为 `board_1.png`/`board_2.png` 盲编号，隐去 A/B 标签与工具来源文字，映射表由主代理保管到 D 判读封存后再揭晓，减少品牌/风格偏见），**先盲写逐岛四问判读与 S-16 对象级复核提示**再给视觉通过/拒因。注意 G01 教训：D 若看旗色像网标，允许 D 调只读脚本核对 `.esch2`/`geometry` 中 `Global Net Name` 与 `NET ATTR` 对象属性，不靠颜色猜（G01 `REPORT.md:280`）。
   - **C（独立电气与需求审查）**：只拿共同题面、双方各自 01 冻结意图（脱去推理自辩词）与重载后 Protel2 导出表/器件 Value/封装清单，独立逐题核：需求条目 `满足/等价满足/漏项/做错`、等价选型 datasheet 依据是否成立、脚功能/极性/上拉/续流/终端/共模绕组接法、显式 NC vs 未提及脚、隔离域（DEV-02 `GND1`/`GND2` 是否 0 短接）、电源地旗策略。C 先独立封存判读。
   - **再对账与互比**：C、D 判读与 03 复算各自封存后，才打开实现者 `REPORT`/`submission` 对账差异（解释不一致项），并做 **A/B 互比矩阵**（需求覆盖、逐脚忠实度、三关分栏、视觉维度：读向/分岛/标签旗标/密度/具体返工点）。**自造开发题没有岳的外部原工程**：对照矩阵中「原工程」一栏明确标 `N/A（自造开放题无外部原件）`，改以「01 冻结意图 + 开放题等价判据」作共同锚，不伪造三方对照。
3. **给 G05 `dual_draw_ledger.py` 的字段建议（与总纲 §3.6:140-147 七项指标一一对应）**：
   - 题集台账：`datasetSplit`（本题固定 `dev`；首次接触时间、题面 SHA-256、源项目/自造题 ID `DEV-01` 等）、`forbiddenAsBlind: true`、`derivedFrom`（衍生题链，同源不跨集）。
   - 运行身份与预算：`side`（`A`/`B`/`B-dq`）、`agentSessionId`（证明一图一责任子代理会话；`revisionOf` 指向同责上一修订轮）、`model`/`reasoningEffort`（不同则记差异说明）、`budgetLimits` 与实际 `steps`/`wallSeconds`/`toolCalls`/`usage`（平台有则填 input/output/cacheRead/cacheWrite）。
   - 指标 1（成图率，分母恒为派题数）：`firstDraftComplete`（布尔，按「能画」口径：真实可解析立创工程、器件/功能/连接不缺大块）与 `threeGatesAllPass`（布尔，三关全过率另列）；分母计入 `failed`/`refused`/`timeout`/`unverified`；`humanAuthoredFirstDraft` 恒 `false`（若为 `true` 该件不得计入首次独立成图分子）。
   - 指标 2（需求覆盖）：`requirementsCoverage: {satisfied, equivalent, missing, wrong}` 与逐条证据指针（C 审结论哈希）。
   - 指标 3（逐脚）：`pinExactMatch / pinDeclaredTotal`、`wrongNetPins`、`multiNetPins`、`explicitNcViolations`、`unmentionedMixedCount`（基准注明 `frozen-intent` 或 `source-netlist`，取重载后 Protel2）。
   - 指标 4（干预）：`interventions: {count, items[]}`（题面外人工提示、代选器件、代写规格、统一 FAQ 答复次数——0 也显式写 `0`；统一 FAQ 两边同文同次数以保公平）；`agentVisualIterations`（Agent 自主看图迭代轮次另记）。
   - 指标 5（工具改动依赖）：`toolChangesDuringRun: [{commitSha, files[]}]`（目标 `[]`；凡靠评测期新改工具画出的单列，不与纯现有工具混账）。
   - 指标 6（耗时）与指标 7（对照差距）：阶段耗时（`01`/`02`/`03`/`C`/`D`）与 A/B 对照差距结构化字段。
   - **七桶归因字段**：每次失败/拒因记 `primaryBucket`（`①需求`/`②知识`/`③用法`/`④反馈`/`⑤流程`/`⑥真缺操作`/`⑦实现故障`）+ `secondaryBuckets` + `evidencePath` + 若判 `⑥/⑦` 必填 `excludedAgentBuckets`、`minimalReproCommand`、`receiptPath` 与 `canBypassFirstDualDraw`（直接复用 G03 `gap_matrix.json` 的字段规范，保证 G03→G05 数据模型一致）。

## 5. 用首轮真实失败驱动 G06–G11 优先级的决策规则（反纸面瀑布）

首轮 3 道开发题（A/B 共 6 张图）跑完后，主代理不按 `G06→G07→…→G11` 死顺序机械推进，而按下面**实测触发条件**排下一波：

| 首轮观测到的真实失败模式 | 优先触发的批次 | 处置原则（流程优先，禁顺手扩引擎） |
| --- | --- | --- |
| ≥2 题在 01 阶段漏掉接口/保护/上拉/地址脚要求、把未提及脚误接电源地、为消警告乱打 NC、或 `needs_user_decision` 与假设混写 | **G06（需求电气）+ G04 模板修正** 提前到第一优先 | 改 01 冻结模板、`requirements[]` 映射与 `explicit_nc` 依据枚举；改完**换一道未见过的新开发题**（新自造题，或同源变体——注意同源变体只算回归集成绩，验证泛化须用不同源项目的新题，总纲 `:151`）验证，不在原失败题上改到绿就宣称泛化 |
| 脚号/极性/库符号不匹配、`SymbolProfile` 脚尖或 rot 文字锚错导致 `draw apply` 在 pin `dx/dy` 处停线前，或位号错 | **G07（器件脚）** 优先于 G09 | 落实「契约先实测后下发」（AGENTS §0.5）：`sch.component_pins`/`getAllPins`/`bboxIds` 真机采样记录进 `design-intent`；区分离线 `from_parsed_symbol` 初值与真机文字锚校准 |
| A 侧多数题连空白容器/页面都建不出来、卡 `createProject` 模式或 `projectUuid`/图幅不对 | **G08（空白工程）** 提前插队 | 先把 G08 做成可复现的在线骨架初始化脚本/SOP（更正 `draw.md:67` 假命令），再谈 G09；若每次都要人工点 GUI 建工程，记为流程阻塞上报岳 |
| A 侧 01 意图正确但 `draw compile` 在多岛/跨边界拒图（非分岛语义写错），白纸 `agent-adjusted` 落不了图 | **先用 G04 分岛/读向规则消语义误拆**；若排除语义问题仍拒，触发 **GAP-10（T1 通用 place/add-wire op）§2.3 单批报批评估**，或经岳授权在单活页用受控路径 c 原子补缺 | **绝不回退去扩 `drawcompiler`/`placement`/`router`**；`GAP-10` 报批材料直接用首轮真实拒图回执 + 最小两器件 `place-component` 复现作为 §2.3 第②步证据 |
| 隔离题 `GND1`/`GND2` 被合并、自定义电源名 `5V_CAN`/`VBUS` 被当信号打标签、岛内短网误打标签 | **G09（器件连线）画法规则与 G04 旗名单执行** 优先 | 这是 S-16/旗策略与归属纪律问题（③/⑤），不是自动布线算法问题：在 G04 强化 `power`/`ground` 名单与「一个旗可汇聚就近脚但不拉母线、跨岛信号才用标签」检查单，落图后由 C 审对象级核查 `Global Net Name` 与 `NET` 属性 |
| 落图完成但 `doc.open` 缓存假读、重编号位号错配、对拍脚本负控也 PASS（恒绿）、DRC/`lint` skipped 被当绿 | **G10（读回恢复）** 与 **G05 台账校验器** 最优先（先于美化） | 连「重载后逐脚真对拍」都没闭环，画出来的任何东西都不能计「画对」；G05 脚本应把「负控未跑/未 FAIL」「`skipped` 非空」「`expectedNetlistChecked=false`」直接判台账校验失败 |
| 重载 Protel2 全对但 D/D 视觉盲读大量拒（读向反、原副边/输入输出左右乱、压字、脚尖急折、成对不对称） | **G11（初稿汇总三关分栏）+ G04 看图自纠 SOP**（C2 修图分栏另计，不阻塞其他题双绘） | 按总纲 G11 口径：G11 只汇总初稿完整工程及三关分栏验证，不要求先做完 C2/C3 闭环才允许正式双绘；视觉拒因按责任子代理修订轮次另存 `r01` 改进，首次独立成图率与迭代后成图率分开记账 |

## 6. 时间与机器资源编排建议

- **并行度**：A 与 B 离线 01 需求冻结、选型核对与离线草稿编写阶段可并行（独立目录、独立上下文、互不读写）；**凡涉及宿主 GUI、官方 `lceda-pro.exe` CLI、bridge 写入、保存/关闭重载、Protel2 导出与原生 PNG 导出的环节，全程串行**（`bridge-real` 全局锁，且同一时间只激活/操作一个目标测试工程窗口）。
- **pytest 与机器纪律**：本阶段与双绘开发阶段 Worker 只跑 `swarm_task.py run-tests` 授权的 L0/L1 点名测试（禁 `-n auto`、禁 `--dist load`）；若需跑 L3 全量须岳逐次明确批准；探针脚本单进程、前台命令带 timeout；结束清理自己起的后台进程（bridge daemon 若是共享既有进程不擅自杀，若是本批拉起则按纪律关停并确认未被自动重拉）。
- **防过拟合检查**：G04 在吸收这三道题暴露的教训后，只允许把「通用方法、检查单、契约用法」写进 SOP（例如「I²C 上拉阻值按常规档位」可以写通用原则，但**禁止**把 DEV-03 的具体 `A2A1A0=101` 接法或 DEV-01 的具体 4 针 J2 定义写进 SOP 当示例模板让子代理背）；任何看过 DEV-01/02/03 的子代理上下文都不得再充当正式盲测的「首次接触陌生题」子代理。
