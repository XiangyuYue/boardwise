# 阶段二开发题 A/B 双绘对比报告（draw-gen-s2：DEV-01 / DEV-02 / DEV-03，split=dev）

本报告记录岳批准的阶段二双绘基线执行结果（R0 原始基线轮）与环境修复后的干净环境确认轮（R1），全部结论以本目录内已入库的台账 manifest、官方 `dual_draw_ledger.py` 报告、复现回执以及本机立创 V4.1.123 只读宿主证据为准。三题均属开发题（`split="dev"`），**永不进入盲测分母**。

## 0. 一句话结论（先给岳看）

- **「先能画」对比**：同题面、同模型池（`kimi-code`/`k3.2-flash`）、同预算（≤40 次顶层调用或 ≤35 分钟）、一图一独立子代理下，参考项目（B，`easyedatool` 离线链）首稿独立完整成图 **2/3**、预算内终稿完整成图 **3/3**；我们（A，`boardwise` 受守卫 P-b 活页链）首轮与干净环境确认轮均为 **0/3 在正式主图页落成完整原理图**。
- **「画对/画好」对比**：B 画出来 ≠ 合格交付。B 终稿责任子代理自报三关 **0/3**（离线工具链未做立创宿主重载三关）；主代理对 B 已封存工程做**只读立创加载补测**后：Protel2 对最初 v1 冻结期望逐脚命中合计 **153/166（92.17%）**（DEV-01 50/50、DEV-02 44/44、DEV-03 59/72；若 DEV-03 按自改 v2 期望另算为 64/64、总计 158/166），但三张 B 图宿主全项 `draw lint` 均为 **4–6 个 ERROR（`skipped=[]`）**，独立 C 电气审查合计需求满足 **49/58（84.48%）**、等价 **3/58**、错误 `wrong` **6/58**（含 S-16 电源/地蓝网标违规），**4 个互不知情的 D 匿名视觉盲审对 B 三张终稿判 `visual_pass_bool=false`（0/3）**，主代理亲眼看原图逐张复核属实。A 因主 P1 未落成图，C 四桶与 pin_match 按台账规则记 **`null`（未审，绝不给空图编分）**，D 对 A 空白主 P1 的匿名反向对照准确判 `is_blank_or_no_circuit=true`、`visual_pass=false`。
- **A 未成图的主因（R1 排除环境噪音后已证实）不是子代理预算或 daemon，而是当前 P-b 受守卫链在三道陌生开发题上撞到的真实引擎/规划器边界**，且三条均已由主代理按原输入最小复现出真实回执：
  1. DEV-01：USB-C `J1` 密节距 EH/接地脚 GND 旗引线在 `069 sec.1` 全方向无合法位置 → `draw compile` `ok=false`、`layout-unsat`、`recovery.route="agent-adjusted"`（exit 5）；而白纸无既有底稿/LayoutPlan 时 `agent-adjusted`/`moveblock` 无法起图，也无岳此前暂缓的通用 `place-component`/`add-wire` 受守卫兜底原语（⑥真缺操作）。
  2. DEV-02：CAN 收发器 10 单位密排脚 `GND2` 电源/地旗簇在 `069 sec.7` 四向梯级全被邻脚/节点挡死 → `draw compile` `ok=false`、`layout-unsat`（exit 5，`can_phy`）；`freeParts` 变体虽模块级可试，但整页最小宽 1396.5 超 1170 图框（`presentation-poor`）且 GND 降级为名称回落（落下去反而违 S-16）。
  3. DEV-03：`draw compile` **两次 `ok=True`**（含 `centered`+`straight` 候选与 R7 归回宿主 core 岛修订），但 `draw plan`（含 `--layout`）均以 **exit 5 `cannot_build_plan`** 拒建：`057 sec.4` 标签桩只试 4 个方向且桩长固定 40 单位，`BZ_EN` 和 `INT` 候选位置四向全被邻网导线或本体封死（回执中候选区间还打印为零长度坐标形如 `(205,460)-(205,460)`，属诊断格式化小瑕疵）。compile 判 `ok=True` 而 plan 才暴露标签载体不可放，说明 compile 的通过并不保证 plan 可建。

按 `AGENTS.md` §0.2/§0.3/§0.5 与岳此前裁定（暂不做通用 `place-component`/`add-wire` 原语、等首轮真实失败再报批；画图批不改引擎），**本轮全程零 `src/`/`tests/` 改动、不改编译器凑图、不跑第三次硬凑**。是否单开引擎/T1 原语开发批，待岳在本报告第 6 节定夺。

## 1. 实验设置、隔离与防污染核验

| 维度 | A 侧（boardwise） | B 侧（参考项目 easyedatool） |
|---|---|---|
| 题面与类型 | 自然语言开放题，三题逐字节相同 | 同左 |
| 题面 SHA-256 | DEV-01 `826e3c5bd3b286c7638afdc68704a8ac78869c22b7c62c6f54beb7c181657654` | 同左（`result_B.json` 与 prompt 文件实测一致） |
| | DEV-02 `41a2ac9cbb4d73c261427d1e7d4efdb2d93c8ca1ed2df6452dffab3da7038756` | 同左 |
| | DEV-03 `517b3756cc30148839d4643fa0feb672a506570b2de3b75555c71de327a98aa7` | 同左 |
| 模型路由（任务回执实测） | `kimi-code` / `k3.2-flash`（A r0 与 r1 全部任务 route 字段实测） | `kimi-code` / `k3.2-flash` |
| 预算上限 | ≤40 次顶层 `code_run` 或 ≤35 分钟墙钟 | 同左（A r0 的 DEV-02 自报 42/43 次超支已如实保留并计 `steps_used=42` 不抹除；DEV-01 30 次/32.58 分；DEV-03 r0 40 次/20.8 分；R1 DEV-02 38 次/29.18 分、R1 DEV-03 35 次/31.45 分均在限内） |
| 责任子代理粒度 | 每题一个独立 owner 全权负责（r0：a-owner-dev-01/02/03-r0；r1：a-owner-dev-02/03-r1），严禁拆岛拼画、禁主代理代画 | 每题一个独立 owner（b-owner-dev-01/02/03-r0） |
| 真机与落点 | A 在立创 V4 `test v4`（`/test v4`，projectUuid `1ea6af15…`）内主代理预分配的**每题独立 Schematic** 两页（Schematic7/8/9 用于 r0，Schematic10/11 用于 r1），绝不碰原工程页 | B 离线生成独立 `.eprj3` 容器目录，封存后由独立补测复制工作副本只读加载进立创 |
| 信息隔离 | A 严禁读 B 目录、参考工具与历史校准，也严禁打开 `test v4` 原有 P10–P25（含现成 USB-C 参考电路）页；R1 额外严禁读 `s2_r0` 全部文件 | B 严禁读 A 产物与用 boardwise 绘图；`sides.B.used_boardwise_drawing_for_B=false` |
| 台账工具 | G05 `docs/verification/draw-gen-s1/G05/scripts/dual_draw_ledger.py`：5 份独立 manifest `validate` 全 `ok=true`（0 error / 0 warning），两份 `batch` `validate-batch` 全 `ok=true`，`report` 正常生成 | 同左 |

## 2. 官方 G05 台账指标（自报三关口径；分母分开不混算）

说明：台账中的 `three_gates_passed_bool` 采用**各侧责任子代理封存时的自报值**，不用主代理事后补测替任何一侧抬高自报三关率。主代理只读宿主补测与 C/D/03 独立审查在下一节单独并列展示。

### R0 原始三题基线（分母 3，`batch_r0.json` → `reports/official_metrics_report_r0_tracked.json`）

| 指标 | A（boardwise） | B（参考项目） | 差值（A−B 百分点） |
|---|---|---|---|
| 首次独立完整成图（first_pass_complete） | 0/3（0%） | 2/3（66.67%） | -66.67 |
| 首稿三关率（first_pass_three_gate，自报） | 0/3（0%） | 0/3（0%） | 0 |
| 终稿完整成图（final_complete） | 0/3（0%） | 3/3（100%） | -100 |
| 终稿三关率（final_three_gate，自报） | 0/3（0%） | 0/3（0%） | 0 |
| 人工干预次数均值 / 工具代码改动依赖 | 0.0 / 0 | 0.0 / 0 | 0 / 0 |
| 平均首稿墙钟（分钟） | 24.562 | 11.268 | +13.294 |
| C 需求覆盖四桶（satisfied/equivalent/missing/wrong） | null（A 未形成成图，not_reviewed=3，不编分） | 49 / 3 / 0 / 6（共 58 项；满足 84.48%、等价 5.17%、wrong 10.34%） | — |
| 终稿宿主 Protel2 逐脚 pin_match（对最初 v1 冻结期望） | null（未落图，不编 0/0） | 153/166（92.17%） | — |

### R1 干净环境确认轮（分母 2，仅 DEV-02 与 DEV-03，`batch_r1.json` → `reports/official_metrics_report_r1_tracked.json`）

- R1 只重测 R0 中因 daemon 托管环境事故未跑到编译器的两题，派两个全新 owner 独立上下文重画（禁读 r0）。B 侧未重画，作为同一封存参考对照填入（`batch_note` 已声明，`ever_used_for_tuning=true` 标明流程提示在 r0 后修订，分母独立为 2，不并入 R0）。
- 首稿独立完整成图 A **0/2** vs B 对照 **1/2**；终稿完整成图 A **0/2** vs B 对照 **2/2**；首稿/终稿三关自报均 **0/2**；平均首稿墙钟 A **30.317 分钟** vs B **11.71 分钟**；干预与改工具均为 0。
- R1 的意义：证明 A 的 0 成图在排除 daemon 掉线与预算超支后依然成立，阻塞点全部是上面列出的编译/规划拒因（`layout-unsat` 与 `cannot_build_plan`），从而把 `③用法/⑤流程` 噪音与 `⑥真缺操作/⑦实现故障` 真正分开。

## 3. 逐题 A/B 实测与 C/D/03 独立审查对照

B 侧宿主证据位置：主补测在本地 gitignored 目录 `E:/boardwise/.tmp_b_side/s2_r0/host_verify/`（DEV-02 r00 官方补测因模块读旧会话 `projectUuid` 竞争未抓到，采用主代理预测试用同一模块从 `sealed/r00` 工作副本只读加载所得且哈希核验未变的 `E:/boardwise/.tmp_b_side/s2_r0/host_verify_test/DEV-02/r00/` 证据；DEV-03 final 模块两轮遇 uuid 竞争后由补测方在锁内只读补采，03-B 已独立核对工作副本与 sealed 哈希 7/7 一致并复算 Protel2）。全程未对 B 调用 `sch.doc.save`，B `sealed/` 清单前后哈希 100% 未变（主代理与 03-B 双重核验）。

| 题号与阶段 | Protel2 逐脚（本页 UniqueId 过滤） | 宿主 `draw lint`（全项真跑 L11 bodies，本页过滤 L12） | 独立 C 四桶（sat/eq/miss/wrong） | 独立 D 盲审（立创原生图） | 03 复核 verdict |
|---|---|---|---|---|---|
| DEV-01 B r00 | 50/50 对 v1 | 6 ERROR（skipped=[]） | 17/1/0/2（20 项） | （本盲审池测 final） | accepted（提交真实） |
| DEV-01 B final | 50/50 对 v1（final 与 v1 同哈希） | 6 ERROR / 0 W / 0 I（skipped=[]） | 17/1/0/2 | visual_pass=false（D: d-vis-blind-r8t3x7） | accepted（仅指证据真实） |
| DEV-02 B r00 | 44/44 对 v1（预测试只读证据） | 4 ERROR L5（skipped=[]） | 16/1/0/3（20 项） | — | accepted（提交真实；注明 r00 官方 BV 竞争说明） |
| DEV-02 B final | 44/44 对 v1（14/14 网集合全等） | 4 ERROR L5（skipped=[]） | 16/1/0/3 | visual_pass=false（d-vis-blind-k4m9q2） | accepted（提交真实） |
| DEV-03 B r00 | 无工程文件（gen exit 1 TOML `regions` 三层括号解析失败），未加载 | 未运行 | null（未成图不编分） | — | accepted（确认 r00 确无 .eprj3 且自报 complete=false 属实） |
| DEV-03 B final | 对 v1 **59/72**（71 可映射脚中 59 中；TP_INT.1 未映射）/ 对自改 v2 **64/64** | 4 ERROR / 0 W（2 L5-dup + 2 L5-rail，skipped=[]） | 16/1/0/1（18 项） | visual_pass=false（d-vis-blind-n6p2v9） | accepted（披露与 v1→v2 实差吻合） |
| DEV-01 A r0 | P1 0 器件 0 导线（主代理 live 实读核） | 未跑（未落图） | null（未成图） | 未送成图盲审 | C03-A accepted（仅指提交真实未造假，明确不可计为图纸完成） |
| DEV-02 A r0 / A r1 | r0 P1 0 器件；r1 P1 0 器件（主 P1 原生图仅图框标题栏） | r1 空白页 lint exit 2 不生成 lint.json，A 如实报三关 false | null（C-A 独立核查 native.png 空白后给 null） | visual_pass=false，is_blank=true（d-vis-blind-w5j7l3） | C03-A r0 accepted（提交真实）；A r1 主代理已亲算 51+53 项清单 SHA |
| DEV-03 A r0 / A r1 | r0 未跑到落图（40 次到顶 NameError）；r1 compile ok=True 后 plan exit 5 拒建，apply 未运行 | 未对成图运行 | null | r1 无 final 原生 PNG | C03-A r0 needs_more_evidence（因 r0 缺 design-intent.json/sha256.json 文件本身未落盘；R1 已补齐 5 件套 SHA） |

### 机器网表全对 ≠ 人眼读对（主代理亲眼核图确认）

主代理亲自用视觉工具打开并逐张核对了 B 三张立创原生 PNG 与 A 空白原生 PNG，确认 D 盲审的核心判读属实，并对 C 审查的 L5 解释作如下交叉修正：
- **DEV-01**：Protel2 50/50 正确（USBLC6-2SC6 本身 1/6 同 IO1 通道、3/4 同 IO2 通道），但图面把 `CC1` 蓝网标贴到靠 GND 地旗的短线上、`VBUS` 蓝标贴邻线，人眼初看易误判 CC 被接到地/电源；J1 左侧 `GND A1B12`、B4A9 处蓝黑字叠成一团；`J3` 端子框内只印 `GND`/`OUT` 文字而未显示 `1`/`2` 脚号、且上方为 GND 下方为 OUT，与「脚 1=5V_OUT、脚 2=GND」的自然读序相反（Protel2 里 J3.1 确实在 5V_OUT，属于符号文本/脚号显示误导）；TP1/TP2 框内 `TP` 黑字与蓝标签重叠；下半页大片空白。
- **DEV-02**：这是「网表对但图读错」的典型实证。Protel2 中 `L1.3` 在 `CANH_T` 网、与 U2.7 连通，但原生图 `L1` 左右两侧绿线旁可见的蓝色标签都印着 `CANH`/`CANL`，`CANH_T` 蓝字只出现在 U2.7 附近——**人眼按可见标签追线必然读成 U2 到 L1 断开、L1 绕组两端同打 `CANH` 自我旁路**。同样 D1.1 与 D1.6 这类问题在 DEV-01 也是标签载体错位所致。C 审查把 4 条 L5 `wire-rail-conflict` 归为 `estimate:true` 估盒误报（认为非真短路即可忽略），但从图面看可见标签确实压线压脚号且与导线实际父网不符——`draw lint` 抓出的标签/导体命名冲突有真实视觉依据。此外 `CAN_RX`/`CAN_TX`/`3V3`/`5V_CAN` 蓝字均压着脚号数字；L1 用方框非绕组符号、多一根底侧裸桩；两只双向 TVS 画成普通二极管图形且分散靠网标连接；JP1 无脚号空白长条；终端电阻 R2 与 JP1 分隔靠 `TERM_MID` 网标跳接。核心隔离纪律（GND1∩GND2=∅、ADuM 方向）经 C/03-B 核正确。
- **DEV-03**：U1.12 旁 `BZ_DRV` 蓝字直接压在脚号 `12` 上；中部 `P5` 附近蓝字重复难辨；`SW1–SW4` 画成内写 `A`/`B` 的长框、`Q1` 画成 `C/E` 方框（非三极管图形）、蜂鸣器为 `-`/`+` 长框；R7–R10 上拉电阻排在远离 SW1–SW4 的右侧 2×2 区域，**与对应按键之间没有铜线、纯靠 `KEY1–4` 网标配对**；`BZ_BASE`、`BZ_NEG` 竖排蓝字跨线贴结点；J2 框旁 `5V_BZ` 叠框线；GND/3V3 处既有地旗/供电短桩又在铜线上打蓝 `GND`/`3V3` 字。

### C 电气审查抓出的具体 datasheet/参数隐患（B 侧）

- DEV-01：
  - **FAULT 代 PG 不等价于真 PG 的所有语义**：题面要求开漏 PG 状态脚，B 用 TPS2553 的 `FAULT`（PG/FAULT）脚登记等价。C 指出：外部经 J2.1 拉低 EN 关断输出时，FAULT 通常会释放为高（不报告故障），此时 J2.2 读到高并不代表 5V_OUT 正常有电——作为「电源正常 PG」指示语义有误导风险（题面允许等价方案但须写明代价，B 已登记等价，C 判 equivalent 并列出风险）。
  - 限流电阻 R5=24kΩ：C 按 TPS2553 比例常数离线估算典型限流约 **1.0–1.1A（约 0.9–1.2A）**，而非 B 自报的 1.4–1.5A——对 ≤1.5A 上限偏安全，但带满 1.5A 负载可能提前限流。
  - TVS SMBJ5.0A：`VRWM=5.0V` 低于 USB 5V±5% 上限 5.25V，钳位电压 VC≈9.2V 高于 TPS2553 输入绝对最大耐压（约 6.5–7V）裕量。
  - 自建符号/封装：U1 无 LCSC 号、标通用 SOT-23-6 但 B 自述 span 2.3mm（常见跨距 2.8mm），J2/J3 也自建模型，PCB 焊盘适配存疑。B 自审漏统计 `Key=Name` 可见线名，误报 GND 网标 0（实测 GND/VBUS/5V_OUT 可见网标大量存在）。
- DEV-02：核心隔离拓扑、方向、电平匹配（TJA1051T/3 用 VIO=5V_CAN 配 5V 侧）正确；隐患为声称 ADuM1201BRZ「B 级=3.75kVrms」缺离线手册佐证（窄体常为 2.5kVrms，仍高于题面下限）、SMBJ12CA VRWM=12V 车载裕量偏小、CMC L1 脚 2/5 属性未经原厂手册核实（悬空处理已披露）、双向 TVS 用单向二极管图形表达。
- DEV-03：**B 声称 PCA9554D 为推挽 IO，C 核实属实**（不是 PCF8574 弱上拉，选型声明正确）。脚序、地址（A2A1A0=101）、4.7k/10k 上拉、按键低有效、Q1 1B/2E/3C、续流管 D1 K→`5V_BZ` / A→`BZ_NEG` 均正确，Ib≈2.2–2.4mA 可饱和驱动，上电高阻+10k 下拉默认关断。主要注意点：须由主机写寄存器把 P7 配为输出才能驱动蜂鸣器响（图面未标注这一软件前提）；v1→v2 期望表改动把 4 脚双公共端按钮改 2 脚 SPST（v1 72 个脚项改 v2 64 个，`KEY1–4` 各删 `SWx.2`、`GND` 删 `.3/.4` 增 `.2`、`TP_INT.1` 改 `TP1.1`）——B 已如实披露该修订，但对最初 v1 冻结表的符合度因此只有 **59/72**（对 v2 才是 64/64）。

## 4. 主代理最小复现与归因证据（满足台账⑥/⑦硬前置）

以下三条全部由主代理用 A 原封未动的输入文件重跑得到（输出只写临时复现目录，未改 A 任何文件），已复制入库到 `repro/`：

| 题号（轮次） | 复现方式与退出码 | 关键拒因原文摘要 | 入库回执路径（相对本目录） |
|---|---|---|---|
| DEV-01（r0） | 离线 `draw compile`（BOARDWISE_NO_AUTO_DAEMON=1），exit 5，`ok=false`，`recovery.route=agent-adjusted` | `category=layout-unsat`，`subject=modules[usb_in]`：`net 'GND' is named by a flag of its own on J1.1 ... (069 sec.1), and no lead fits anywhere around that pad`（7 variants refused；GND 已 1 处从导线降级为名称仍拒） | `repro/DEV01_r0_compile_result.json` |
| DEV-02（r1） | 离线 `draw compile`，exit 5，`ok=false`，`recovery.route=agent-adjusted` | `category=layout-unsat`，`subject=modules[can_phy]`：`net 'GND2' cluster 3/3 ... (069 sec.7)`，U2.2 旁 (-40,-5)/(-40,15) 10 单位间隔即为宿主连接节点，所有引线梯级受阻，7 variants refused | `repro/DEV02_r1_compile_result.json` |
| DEV-03（r1，r00_plan4 与 r01_plan 两例） | 锁内 `draw plan --layout ... --page e250e27f1d888a77`（只读重读页，不跑 apply），两例均 exit 5 | `[refused: cannot_build_plan]`：`net BZ_EN: the label at (205, 500) has no free name stub (057 sec.4)`（down/right/up/left 四个固定 40 方向分别撞 P4_PU 线端、P6_PU 导线、3V3 导线、U30 本体）；`r01` 改后 `net INT ... at (730, 730)` 同四向受阻 | `repro/DEV03_r00_plan4_plan_stderr.txt`、`repro/DEV03_r01_plan_stderr.txt`（stdout 同名） |

补充严谨性说明：DEV-03 中 A 的 `design-intent.json` 确将 `INT` 列入 `forbiddenLabelNets`（主代理实读 9 个网中含 `INT`），但按 `docs/draw-agent-workflow.md:201` `design-intent.json` 是流程记录而非 `compile` 直接输入，因此本报告不把「规划器直接违反 PresentationSpec 禁标参数」当作已证结论；已证事实是：A 的 01 禁标意图未转化为使编译/规划链避免为该网生成标签的有效声明，且生成标签后 057 sec.4 固定 40 桩无回退导致 plan 整页拒建。

台账 `attribution` 填写规则：判工具桶⑥/⑦均已在 manifest 中附非空 `excluded_agent_buckets`（逐项写明①–⑤已排除范围与仍存的次要③/⑤因素）、`minimal_repro_command`（输出指向 `.tmp` 临时目录，不覆盖入库证据）与指向本目录 `repro/` 跟踪文件的 `receipt_path`；R0 DEV-02/03 主因确属环境/流程事故，如实归 `primary_bucket="⑤流程"`，不硬套工具桶。

## 5. 宿主机安全、git 与纪律核验记录

- **立创宿主未重启、未崩溃**：执行前后 `lceda-pro` 主进程 PID `71540`（2026-12-26 14:20:17 启动）与 `71548`/`73760`/`74712`/`74796` 全部原样健在。全程零裸拉 `lceda-pro.exe`、零 `boardwise lceda`、零针对立创的 `taskkill`、零 `sys.set_document_source`/`getDocumentSource` 灌源码、零官方离线 `format validate`（按 R5 事故禁令未运行官方 exe，故官方 `format validate` 三关项**明确记为未执行**）。
- **test v4 原页零改动**：原 `Schematic2` P10 磁盘文件 `E:/LC Project/test V4/sch/Schematic2/p10.esch2` SHA-256 在会话开始与全部 A 轮结束后均为 `6528e89bcbfc8edd7b535478968a551f7d3fe0c4c85650f59ad29073faae0f56`。A 三题主 P1 经主代理 live `sch.geometry` 逐页实读均为 `businessCompCount=0, wireCount=0`（证明 A 自报「主 P1 未落图」属实，未把半成品脏图留在主 P1 冒充）。所有 A 写入仅发生在主代理预分配的新 Schematic（Schematic7–11）的 2 页内，主代理随后新建 r1 页时已核对存在并 preflight ok=true。
- **仓库与 git 零引擎改动**：`git diff --stat` 为空，`git status --porcelain` 仅原有他人 3 项未跟踪（`%SystemDrive%/`、`docs/verification/isolated-opto-landing-1222/`、`dsh-plugin/pnpm-lock.yaml`，主代理未触碰）；`src/`、`tests/`、`tools/`、引擎与序列化库零改动；本报告目录不含任何 `.epro2/.eprj2/.eprj3/.epru/.esch/.esch2` 工程容器或其改名副本（R4 合规）。
- **boardwise daemon 两次中断的根因与披露**：R0 A2 遇到的 daemon 退出，根因是主代理把 daemon 作为 `code_run` Node REPL 进程的子进程拉起，DSH 回收/重启 REPL 进程时连带终止了 daemon（非立创故障、非 boardwise 源码缺陷）。A2 按纪律未自行拉起 daemon；A3 在 r0 中曾在 Node 全令牌环境执行一次 `boardwise bridge start` 恢复 boardwise daemon（仅 Python bridge 服务，未触碰 `lceda-pro.exe`），随后 A3 因自身预算到顶停止。R1 开跑前改用 PowerShell `Start-Process -WindowStyle Hidden` 独立托管 daemon 并核 connector 重连，R1 全程 daemon 未再退出。补记一条工具事实：live `draw lint` 源码分支不填充 `bodies`（页内 ≥2 器件时恒把 `L11-part-overlap` 列入 `skipped`），因此本批 `capture_gate` 统一用抓同刻 `geometry` + `bboxIds` 实测本体框 + SVG + 本页过滤 EasyEDA 网表的**离线生产 `draw lint --snapshot --render --bodies --netlist`** 执行，使 L11 真正运行并如实记录 `skipped`（非篡改 `skipped` 数组；B 侧 `skipped=[]` 亦均为此真实测量口径）。

## 6. 下一步建议（需岳拍板的独立批次，本报告不代批、不动引擎）

本轮已经达到岳设下的前置条件——**拿到「首轮真实失败」的最小复现与宿主证据**。按 `AGENTS.md` §0.3（三步报批）与岳此前「首轮真实失败后再谈通用 place-component/add-wire 原语」的裁定，建议岳在以下两项中裁定优先级（均属单独引擎开发批，须单独授权后才动 `src/`）：

1. **选项 A（推荐先批 T1：通用活页受守卫放置/连线原语）**：在 `ChangePlan`/`edit` 增加受守卫的通用 `place-component` 与 `add-wire`（或等价通用 op），具备参数闭键、页/工程身份守卫、`bridge-real` 锁、放件后 `component_pins` 回读对位、连线后网表/几何双回验、stale/超时回读不重试与 after-proof，使 `agent-adjusted` 主链能真正从空白页起步（而不是像今天 P-b `compile ok=false` 时白纸无链可走）。这与 AGENTS §0.2「`agent-adjusted` 是受守卫官方主链」方向一致，也能直接覆盖编译器首稿拒图时的局部调整。
2. **选项 B（P-b 辅助链最小引擎修复，按 SKILL §5B 先侦察）**：针对 `069 sec.1/sec.7` 10 单位密脚 GND/电源旗梯级无路（含密排壳脚共簇/母线短桩汇旗表达）与 `057 sec.4` 固定 40 标签桩四向刚性、以及 `compile ok=True` 不保证 `plan` 可建的断点，先派纯侦察子代理给出「哪一行决定、三种最小通用改动、预测读数与回归面」，经岳批准后再实施，绝不按题型硬编码、不放宽页框/阈值。
3. **提示「画对/画好」阶段的现成对照资产**：B 侧参考图在 S-16 电源旗、标签贴脚/载体重叠、岛内短支路实线化与符号识别度上暴露出系统性短板（本次已用统一机器尺 + C + 盲视 D 定量定位）。我们自己的引擎若推进上述能力，验收尺可以直接复用本批固化的 `compare_nets.py`（本页 UniqueId 过滤 + 3 内建负控）、`capture_gate.py`（L11 真跑的 `draw lint`）与匿名 D 盲审流程，避免「网表全绿但图读不懂」。

## 7. 入库清单与本地文件索引

- 台账与报告（均已用官方脚本在跟踪路径实跑校验通过）：`manifests_r0/*.json`（3 份）、`manifests_r1/*.json`（2 份）、`batch_r0.json`、`batch_r1.json`、`reports/official_metrics_report_r0_tracked.json`、`reports/official_metrics_report_r1_tracked.json`（运行 `report` 时生成的跟踪路径 provenance 报告）。
- 原始 result 快照：`result_A_*.json`（5 份）、`result_B_*.json`（3 份）；C 审查结果摘要：`c_reviews_summary/*.json`（5 份）；D 盲审判定与盲审后公开映射：`d_blind_summary/*.json`；主代理最小复现回执：`repro/*.json`、`repro/*.txt`。
- 原生渲染 PNG 与立创加载工作副本（本地 gitignored，不入 git，防止容器/参考产物膨胀）：
  - B DEV-01 final 立创原生 PNG：行内路径 `E:/boardwise/.tmp_b_side/s2_r0/host_verify/DEV-01/final/native.png`
  - B DEV-02 final 立创原生 PNG：行内路径 `E:/boardwise/.tmp_b_side/s2_r0/host_verify/DEV-02/final/native.png`
  - B DEV-03 final 立创原生 PNG：行内路径 `E:/boardwise/.tmp_b_side/s2_r0/host_verify/DEV-03/final/native.png`
  - A r1 DEV-02 主 P1 立创原生 PNG（空白图框实证）：行内路径 `E:/boardwise/.tmp_a_side/s2_r1/A/DEV-02/sealed/final/gate_r00/native.png`
  - B DEV-01/02 r00 与离线软件渲染：分别见上述 `host_verify` 各轮目录与 `E:/boardwise/.tmp_b_side/s2_r0/B/<DEV>/sealed/`（SHA-256 清单未变）。
- 未做/未闭环项汇总（绝不冒充完成）：A 三题主图页 0 成图、无 A 成图 C 四桶与 pin_match（台账为 `null`）；B 侧自报三关 0/3、统一补测视觉独立闸 0/3 通过；官方离线 `format validate` 因 R5 未执行；C 对 B 各题四桶条目数不完全相同（20/20/18 为各题原子项拆解结果），汇总已用官方脚本按总项加权计算并分开列出逐题值。
