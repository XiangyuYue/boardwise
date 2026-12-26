# 原理图绘制线长期开发流程与路线总纲（draw-development-process）

> **定位**：本文件是 boardwise 原理图绘制能力的**长期开发流程与路线纪律总纲**，为跨会话、跨压缩上下文、跨 harness 的连续开发而写。
> 它把岳已裁定的目标（**路线目标为 Agent 泛化**：先「能画」再「画对」后「画好」，覆盖 C1 最初底稿初稿 → C2 修图 → C3 审查后的修改全生命周期；通用编译器算法扩充路线已判错）、独立双绘与留出防污染、阶段门、三阶段换上下文交接、交付三关与真机持久化闭环、反虚报与 git/回收站/测试/文档治理收拢成一份可长期执行的合同。
> **反沉积**：本文件原位维护当前事实与稳定规则，不叠日期补丁段、不堆逐批流水；当前批号状态看 `tasks/draw-line.md` 与 `docs/handoff.md`，具体批次读数看任务书与 `docs/verification/<批号>/`。

## 1. 权威顺序与每次开工必读（防失忆硬闸）

1. **规则权威顺序**（冲突时自上而下，严禁拿交接摘要/checkpoint 笔记当规则）：
   - `AGENTS.md` §0「现行文档与路线铁律」（最高执行优先级）及红线/Swarm 硬约束；
   - 总 SOP `.agents/skills/boardwise/SKILL.md`（通用纪律、R1–R4、git/删除/保密）与专项 SOP `.agents/skills/boardwise-draw/SKILL.md`（分岛、成对、两道闸、§5B 独立验收、§5C 原生纪律、§6 修复优先级）；
   - 本文件（长期流程、全生命周期路线与阶段门）；
   - 操作手册与资产盘点：`docs/draw-agent-assets.md`（先查复用面，不另起第三套模型/布局器/执行器）与 `docs/draw.md`（工程级生成路线、preflight、move-block、命令面）；
   - 当前状态指针：`tasks/draw-line.md`（派单入口与当前队列）、`docs/handoff.md`（状态快照，**非规则权威**）。
2. **每个新会话、每次上下文压缩或 checkpoint 续接、每次领受画图或改绘制工具任务时的第一个动作**：只读打开现行 `AGENTS.md` §0、两份 SKILL 与本文件，再按需读 `docs/draw-agent-assets.md`、`docs/draw.md` 对应小节、`docs/schematic-style-spec.md`（S-01…S-22 与 P7 拒收清单）和 `docs/draw-staged-collaboration-contract.md`（01/02/03 合同）。不得凭记忆中的路线名、命令名、脚坐标或旧参数开干。
3. **工具入口按会话实际核对**：DSH 会话若注册了 `boardwise_draw_workflow`，按 `boardwise-draw` SKILL 先调它并读其 `requiredReading`；若未注册（旧插件或新会话未热加载），不把缺工具当入口闸报错，直接用仓库 `.venv/Scripts/python.exe -m boardwise.cli ...` 与文件工具推进。
4. **讨论与文档落盘不等于执行授权**：本总纲与 `tasks/draw-line.md` 的路线/排期更新只确定方法与分工，**不授权**改引擎代码开发、新拓扑实测、真机/bridge 写入、题集扩投实测、发版或 push（完整边界见 §2.1）。

## 2. 产品目标、当前优先级与路线死刑线（岳裁定）

### 2.1 全生命周期目标（C1/C2/C3）与本版「能画 → 画对 → 画好」

绘制能力的长期目标是覆盖三段全生命周期能力，分段建设、各自独立验收、最终串成闭环；本版本在 **Agent 泛化** 路线下按「先能画 → 再画对 → 后画好」推进：

| 编号 | 能力 | 定义与可验收结果 |
| --- | --- | --- |
| **C1 最初底稿初稿** | 从自然语言需求、参考原理图或既有电气源事实（源网表 / `.eprj3` / `v4-facts`）出发，由 Agent 提取并冻结意图、确认器件脚网后生成**第一版完整可读原理图底稿** | 有来源指纹与输入哈希、冻结 `design-intent`；器件身份、脚网、NC 对冻结意图（开放设计）或源网表（指定复现）一致；满足 §4.4 三关与持久化闭环 |
| **C2 修图** | 对已有底稿做**受守卫的局部迭代精修**（移件、旋转、附件/标签/旗标随动、文字挪位、导线局部重画） | 改动局部化：未涉及器件位姿、脚尖、导线顶点、文字框的差分为零（或有逐项申报理由）；不冲掉人的手改；每步重验逐脚与三关 |
| **C3 审查后的修改** | 从审查线 `Finding` / `checkup` 报告生成并执行**受守卫的局部修改**并复验 | 先区分「图画错（忠实度修复）」与「源电路设计问题（设计变更，须岳/设计者确认）」；修改后重跑原规则确认消除、对比前后 findings 无未解释新增、重过三关 |

- **目标是 Agent 泛化，不是编译器泛化（岳 2026-12-26 终裁）**：泛化的是 Agent 从自然语言/原理图理解需求、搜资料确认器件与脚网、判断组织电路、调用通用受守卫工具、看原生图自我纠错的能力；**不能强迫用户备网表**，也不靠扩充通用编译/布局/布线算法冒充泛化。
- **本版三阶段能力口径（「能画 → 画对 → 画好」是内部推进顺序，不是降低交付红线）**：
  - **先「能画」**：产出**真实可解析的立创工程**（`.eprj3`/`.esch2` 经官方 `format validate` 通过、宿主能真实加载），器件、功能模块、电气连接**不缺大块**，不是空白页或只摆几个器件的半成品。**离线产物/离线渲染仅是候选，不可交付。**
  - **再「画对」**：需求覆盖无关键漏项，逐脚连接与 01 冻结意图（开放设计）或源网表（指定复现）一致，NC、隔离域、电源/地旗与标签边界正确，过真机重载 Protel2 逐脚核对。
  - **后「画好」**：读向清晰、功能分岛与成对支路一致、文字/旗标不压不藏、走线简洁无多余绕行，过 `docs/schematic-style-spec.md`（S-01…S-22 与 P7 拒收清单）与独立视觉闸，并能做 C2/C3 精修。
  - **与交付三关红线的分界**：任何端给用户的原理图仍必须 **§4.4 三关全过 + 真实写入→宿主保存→关闭并从磁盘重新加载→Protel2 逐脚通过 + 原生 PNG 亲看**。只到「能画」而未过三关的产物只能留在证据目录记「未验收」，不得交付。
- **当前优先级与分工顺序（岳 2026-12-26）**：**原理图绘制优先**，审查线暂不独立推进新功能批（发版、L4 评测扩充、独立审查扩项等挂起待岳另点名），只保留服务绘制的协同接点（01 源/脚号/极性核对、02/03 电气与隔离核对、C3 审查后修改链）。绘制线分工顺序：**G01∥G02（可并行）→ G03 → G04 与 G05（可并行）→ G06 → G07 → G08 → G09 → G10 → G11 → 双绘实战 → 陌生题复验**（G03 独立分析、主代理复核，G04 主代理统筹；各批负责人/产物/依赖见 `tasks/draw-line.md`「当前待派队列」；Worker 不改共享热文件，SOP/SKILL/台账由 Integrator 单写）。精力建议比例 **40/25/25/10/0** 按工作性质划分（**Agent 工作流程/Skill/工程判断与工具使用 40%、通用基础绘制工具与真实工程操作 25%、陌生项目双绘/泛化评测/差距分析 25%、电气核对/真机验证/质量保障 10%、通用自动布局布线编译器扩充 0%**），**绝非生命周期阶段比例，仅为建议精力分配，不削减任何一项质量与验收标准**（本口径仅此一处完整定义，其他文档交叉引用本节）。2026-12-23～25 FOC 自动绘制与整页编译扩充尝试已废弃；FOC 整板重开前必须先完成对应阶段验收与岳专项审批，严禁直接开画。
- **授权边界（硬）**：本次路线裁决及本文件更新**不授权**开发改码、新拓扑实测、真机/bridge 写入（仍须任务书逐字点名 V4 `test v4` 等授权目标、R1–R3 与 `bridge-real` 全局串行）、新题集扩投实测、发版（tag/release）、push 远端或 L3 全量测试；以上各项均须岳按现行纪律逐次点名批准。

### 2.2 已判死刑、严禁复活的路线（2026-12-25/26 回退事件教训）

1. **通用自动编译器/布局器/布线器算法扩充**：严禁复活或变体重写 `jointcompile`、`wp-*` 式整页突破、紧凑内收/全局参数扫描、全局关系搜索/退火/CP-SAT/A* 协商扩容；原则上不再为出整页去扩 `drawcompiler.py`、`placement.py`、`router.py`、`islandlayout.py`、`pagecompiler.py`（这些文件在基线内保持现状，改动须满足 §2.3 三步例外）。
2. **硬凑编译器**：编译拒图或返回 `recovery.route="agent-adjusted"` 时，必须转入受守卫主链或如实报受阻；严禁改规格拆功能岛/换岛名/放大页框/放宽阈值/加预算硬凑 `ok=True`。`draw compile` 只是产生初始草稿的辅助链与对照尺，不是正统唯一入口。
3. **绕过受守卫接口手搓平行系统**：禁止另写一次性 Python 布线器、手摆全图线段坐标生成器（12-22 `evidence/sch-agent-flyback-full-1222/draft.py` 手写 `PLACEMENT` 表拼 `LayoutPlan` 的做法只证明「Agent 语义判断有效」，**不可作为生产链**）、自搓底层文件序列化格式，或用 `set_document_source`/任意 JS 绕过 plan/apply 守卫。
4. **冒充验收**：单测/mock/fake apply 绿灯、`geometry_sha256` 指纹不变、`doc.open` 切 tab 回读、`saved_unverified`、离线灰框预览，一律不等于「真机可用」或「交付通过」。

### 2.3 改引擎/工具代码的唯一例外（三步齐全才可立项）

1. **先核对意图与工具用法**：按现行 SOP 检查输入规格、脚号、脚名、C 号绑定、姿态参数（区分 LayoutPlan/file 角与宿主 API 角、raw 角与 editor 角）、符号 profile 是否真机实测；先排除调用契约传错。
2. **最小复现证明受守卫接口做不到**：用最小输入与真实回执复现并记录：想画什么、用了哪个现有接口、预期与实际差在哪、为何现有合同/工作单无法表达或正确执行。
3. **事先向岳报告并获明确批准单独开引擎开发批**：写明窄域范围、复用哪个现有 planner/checker/executor、唯一文件白名单、禁触清单、≥2 变异与真机闭环判据。三步缺任一，「顺手修工具/扩底层」即范围漂移，立即停止。获批的工具缺口修复也必须**单独成批**（一批只补一个通用缺口、一个文件域、一个完成条件），严禁夹在画图或双绘批里顺手改。

### 2.4 外部参考工具（`easyedatool` 等）的使用边界

- **定位改判（岳 2026-12-26 终裁，覆盖早先 R-B 提案）**：`easyedatool` 等外部参考工具**只作独立双绘 B 侧的独立参照流程、离线对照基准与机制研究材料**。旧「R-B：参考工具作 boardwise C1 可选初稿通道/适配器」**已撤销**，不再是待选或默认路线，**绝不作为 A 侧初稿来源、底稿或布局输入**，任何派单不得再以「待岳批 R-B 适配层」立项。
- **B 侧隔离运行**：B 侧在独立上下文与独立目录中按其自身 `pages` 流程运行，只写指定输出目录；**不随开源仓库分发/打包**其闭源二进制。B 侧工程、中间 TOML 与输出绝不流入 A 侧。
- **保密铁律（R4/R4b 与 L2 口径）**：联网拉库（如 `lib pull`）只按**单个公开 C 编号或单个 MPN** 查询，绝不发送网名、位号、工程名、电路功能或组合器件信息；公司板在任何公开产物（文档、测试名、提交说明、报告）里只用 `PCB1`/`PCB2`/`PCB3` 匿名代号；工程容器（`.eprj3`/`.esch2`/`.epro2` 等）与派生副本永不入 git。

## 3. 技术路线框架：Agent 泛化路线、统一修图底座与双绘评测

### 3.1 Agent 泛化方法论与核心责任

- **Agent 对整图与五职责负责**：以原理图设计工程师身份工作——① 从**自然语言或参考原理图/工程**提取需求与电气关系（不强迫用户备网表）；② 搜官方库/datasheet/资料确认器件型号、C 号/MPN、封装与脚号脚网；③ 判断与组织（功能分岛、主功率/信号链、读向、跨岛边界、旗标/标签分工）；④ 使用**通用现有受守卫工具与官方工具**落图和修改；⑤ **看原生渲染图纠错**（对照 P7/S-01…S-22 修画法，不改判据）。
- **窄域确定性构造优于通用搜索**：参考工具 `easyedatool` 快、稳、能出图的根源不是强布线器，而是**窄语法（核心件 + 一脚附件）+ 固定行距/车道几何 + 单次直通 + 连不上/跨核心/多脚/排不下时换表达方式（标签/旗标）而非重摆器件**。我们吸收「确定性窄构造 + 显式降级」的画法原则，但表达方式必须守岳的规格（S-12/S-15/S-16/S-22）：功能主链与有铜短链优先同岛实线，跨岛/长距信号用标签、电源地用旗标；当强行拉实线会导致穿体、压字、跨域短接、脚尖急折或无必要绕行时，优先修语义座位/局部关系或采用合法标签边界，绝不放宽判据。该原则指导 Agent 组织画法，**不授权把它写成新的自动编译引擎**。
- **原生符号与实测文字锚优先**：初稿优先用立创官方库真实符号与真机实测 `SymbolProfile`（含原生符号内部图元、脚号、pin tip、文字锚），不用通用空框冒充光耦/变压器/二极管原生图形；`--profiles` 必须真机量过，缺实测 profile 或文字锚未校准如实写「未验收/受阻」。
- **位号/值不隐藏**：R/C/L/IC 位号和值永不隐藏（S-21），任何器件位号永不隐藏；拥挤时调间距或调整合法文字侧位，不靠删字/藏字通过。
- **双真相与回放对账（防重生成冲手改）**：把「逻辑/电气真相」（冻结电气表与 `design-intent`、开放设计经确认的需求、或指定复现的源网表 `CircuitSpec`）与「画法快照」（当前受守卫的器件位姿、导线折点、附件与文字位姿记录）分开管理。局部修改更新画法快照并留变更记录；后续如需重跑底稿生成，必须做**增量对账**：保留已锁/手改合法位姿与文字偏移，已删件清线，新增件放合法空位，换网改连线/标签；无法对上的项逐条具名报告并停下裁决，**绝不静默重排覆盖**。

### 3.2 C1 初稿路线定案：Agent 自主组织 + 受守卫落图（撤销 R-B/R-C 待选）

**岳 2026-12-26 终裁**：C1 初稿不再在 R-A/R-B/R-C 间「待选」，也不默认自研构造器；定案路线是 **Agent 泛化自主完成需求→器件脚网→整图组织→调用现有受守卫工具落图→看图迭代**。三条历史路线去留：

| 历史路线 | 现行定位与实测边界 |
| --- | --- |
| **R-A：`reference-replay` 参考回放** | 仅作已有参考页时的回放/对拍历史资产（`reference-replay`，如 `engines/pageimport.py`）；`import_page` 的 `strict=True` 拒未支持图元，离线 `edit plan --layout` 产物可读不可执行（`edit apply` 三重锚拒）。不是陌生需求泛化主路线 |
| **R-B：外部工具作 C1 初稿通道/适配器** | **已撤销，只作独立参照**：不作 A 的初稿源、待选或默认主路线；`easyedatool` 仅在独立双绘 B 侧按其 `pages` 独立运行作参照（§2.4、§3.5） |
| **R-C：自研窄域非搜索初稿构造器** | **不作默认路线、不自动立项**：历史编译器扩充已判死刑（§2.2）；个别真工具缺口只能按 §2.3 三步例外单独报岳批准 |

- **白纸能力如实边界（不虚报）**：
  - boardwise **自有「白纸/自然语言自主生成整页并三关通过」的能力尚未证明已通**。历史 `draw compile` 只在部分题型/显式声明下出过草稿（713A 四题首编全过，并联扰动仅 LDO/光耦过逐脚，后续视觉另有 fail）；丙校准（`ref-calib-1226`）双方宿主三关均未做/未验收（实测读数见 `docs/verification/ref-calib-1226/REPORT.md`）。离线页视觉 PASS 也不冒充原生/生产交付（§7.1 教训 2）。
  - **`move` 不能无底稿起图**：`draw move-propose` 需要既有 V4 页 `--evidence` 或已编译 LayoutPlan `--layout`，`moveblock` 在已有图元上做移动与重连线；**它不能在空白工程凭空生成器件与初稿**，只承担已有底稿上的 C2/局部修图（边界见 §3.3）。
- **A 侧现行受守卫落图通道（只复用通用工具，不另造平行序列化/布线器）**：
  1. **新建整份/多页工程走 `.eprj3` 离线工程生成路线**（唯一操作手册为 `docs/draw.md` 的 Project-file generation route 小节）：官方 `lceda-pro` CLI 新建独立 `.eprj3` → 按手册与 `core/pageframe` 实测图幅组织离线 `.esch2` 页，并复用现有 `eprj3gen` / `boardwise draw eprj3`（`audit-page`、`sync-flags`、`grid-audit`、`snap-grid` 与模块层 `ensure_flag_library_blocks`/`plan_label_placement`）做库块、旗名坐标、5 网格与 Gate 1 自审 → 官方 `format validate`（`error=0, warning=0`）→ 宿主隔离工程重载 Protel2 逐脚 + 原生 PNG 三关。徽章工程证明该通道本身可走通，不等于任意陌生电路已泛化通过；禁止自搓底层文件序列化格式。
  2. **单页/受控辅助编译草稿**：`profile → draw preflight → draw compile → draw plan → draw apply`（须实测图幅 `--preflight`，不默认 A4；拒图或 `recovery.route="agent-adjusted"` 转主链或如实报受阻，严禁改规格硬凑或扩编译器），产出记 `automatic`，只作草稿/对照。
  3. **既有图元局部修改**：`agent-adjusted` 主链（§3.3）负责初稿后的看图纠错、C2 修图与 C3 审查后修改。所有 agent 局部调整记 `agent-adjusted`，与 `automatic`、`reference-replay` 分开记账，不混账。
  - **离线仅候选**：离线 `.esch2`、离线 LayoutPlan、fake apply 或工具自带渲染结果都只是候选；未经宿主真实加载、保存重载 Protel2 与原生 PNG 三关，不得写「已画出可用工程」。

### 3.3 C2 修图与 C3 审查后修改的统一执行底座（复用清单，不另起执行器）

- **局部几何/导线主链**：事实查询（`draw explain`、`draw v4-facts`、宿主 `doc.list`/`geometry`/`component_pins`/`netlist`）→ Agent 语义判断 → `boardwise draw move-propose`（v1 `--evidence` / v2 `--layout`）→ `edit plan --move --work-order`（`engines/moveblock.py`：目标空闲、内部线平移、边界线正交重画、附件规划、after-proof、逐脚后置条件与 netlist identity）→ 授权后 `edit preview` / `edit apply`。
- **文字/属性微调**：复用 `PlanAttributeMove` 与 `sch.move_attribute`（对应参考 `caption` 挪位号/值能力），只动目标 ATTR，完成后回读 `value`/`x/y`/rotation/alignMode；网名可见性调整遵守「不隐藏读者理解连接所需的名字」（`boardwise-draw` §5A）。
- **已落基线的局部能力与其边界（写任务书前按 `docs/draw-agent-assets.md` 最新表复核）**：
  - 已支持（多为离线 after-proof / fake apply 证据，真机未逐项验收）：v1 整块平移；附件 `keep` / `move-with-group`（限一脚一直 stub 一末端附件的简单形状，弯 stub 不支持随动）；700T netflag `delete+place_power` 替换、V4 wire-attr 换 id、边界线 `wireRoutes: straight`；700AB 远端标签 `move-to` 到 5 网格点；v2 **单个未镜像普通器件** 0/90/180/270 旋转+可选平移（附件仅 `keep` 或窄 `move-to`）；显式 `wirePaths` 与 700AF 两种窄锚共享干线（同网 sibling 内部顶点派生 T / 接未受影响同网端点）；700AL v1 多器件平移下既有 T 唯一重证迁移。
  - 明确具名拒绝/未闭环：镜像件/多器件同时旋转/CBB/netflag 旋转；无 wire 直接脚附件；`wire-attr` 的 `move-with-group`；无法由 after `wireOps` 唯一重证的受影响线既有 junction；任意 T 或跨未受影响线 T。语义 `isolate_part`/`attach_part` 目前只有 `engines/islandedit.py` 数据 API（无 CLI、不产 ChangePlan、不写画布）。`LcedaApplier`（`lcedaapply.py`）只有内部 API、只接受空 baseline 离线计划、无公开 verb。
- **C3 审查后修改闭环纪律**：
  1. 先读 `docs/review-sop.md` 与现有 `edit` 命令实现，核实从 finding 生成 `edit plan` 的现有入口（不凭记忆写参数）。
  2. 把每条拟处理 finding 分类并写进计划：
     - **图面忠实度问题**（连线/标签与源网表不符、画漏脚、NC 误接、布局遮挡导致误读）→ 按源事实修图，不改 `CircuitSpec` 电气定义；
     - **源设计本身问题**（审查规则报出的器件选型、缺上拉、压差、耐压、脚功能冲突如 `BOOT0_N` 接错脚等）→ **属电路设计变更**，只生成修改提案（改值/换料/换封装/改接），**必须取得岳或设计者明确确认**后才能进 `edit preview`/`apply`；AI 不得替工程师接受风险或擅改源网表。
  3. 执行后闭环：宿主保存与从磁盘重载回读 → 逐脚网表核对 → **重跑触发该修改的原审查规则**确认目标 finding 消除 → **对比修改前后全量 findings**（只允许申报过的目标变化，新出现的 ERROR/WARN 必须解释或判退回）→ `draw lint` → 原生 PNG 独立视觉。

### 3.4 两类正式题面与需求、等价、逐脚验收口径

- **两类正式题面**：
  1. **自然语言需求题**：题面只给功能、供电/性能、接口与约束等自然语言需求（不附现成网表）。Agent 自行提取电气需求、搜资料确定器件与脚网、补全原理图拓扑并冻结意图，**不得要求用户先备网表**。
  2. **原理图/指定复现题**：题面给参考原理图（图/PDF）或既有工程（原件由岳提供并保留），要求理解并复现/重画电路。Agent 从图纸/工程提取器件、脚网与结构，查资料消歧后对源复现。
- **开放设计允许等价**：自然语言开放题没有唯一标准答案——在满足题面功能、电气应力、接口与约束前提下，**允许等价器件选型、等价电路实现与合理参数取值**。每处等价/替代须写明 datasheet 参数或脚位依据并登记进冻结意图；与原工程不同时，在对照表中区分「合理等价」与「漏项/错项」，既不因与参考选型不同就误判，也不拿「等价」掩盖漏功能。
- **关键不明先问**：凡影响电路正确性或安全性的关键歧义（供电电压/功率等级不明、隔离耐压与安规边界不清、关键接口协议/极性冲突、题面自相矛盾），必须先停下问岳/设计者（记 `needs_user_decision`），严禁擅自编造；非关键的常规细节（如常规档位内选去耦容量）可作合理工程假设，但须显式列入 `assumptions` 并披露。
- **逐脚核对基准分两类**：开放设计**逐脚对自己 01 冻结并经确认/登记的期望电气表核**（Gate 1/Gate 2 的 `expected` 取自该冻结表，显式 NC 与未提及脚分列）；指定复现/给定源工程题**对源工程/源网表逐脚核**。期望基准必须在 01 阶段冻结并记 SHA-256，严禁画完后改期望表迁就图纸。

### 3.5 独立双绘（A/B）与 C/D 独立评审规程

- **岳出题与原件封存**：正式题由**岳挑选优秀开源项目**（或提供原理图/工程）出题；岳/评测侧**保留原件**并记录来源、版本与 SHA-256。A、B 拿到的题面逐字相同（开放题两边都不附隐藏源网表或隐藏原件）。
- **A/B 公平双绘硬规则**：
  - **同题面、等预算、同模型尽量相同**：同一正式题 A、B 用完全相同的题面文本、相同的步数/时间/token 或工具调用预算上限；模型型号与推理档位尽量相同，不能一致之处（模型版本、上下文、工具面差异）逐项披露。
  - **分工固定**：**A = boardwise 侧 Agent**，自主使用 boardwise **现有受守卫工具**（现行 `.eprj3` / `agent-adjusted` 通道、官方 `lceda-pro` 校验等）画整图，不得调用 `easyedatool` 生成自己的底稿/布局/网表；**B = 参考侧 Agent**，用 **`easyedatool` `pages`** 流程独立画整图。
  - **独立上下文与文件、不互喂**：A、B 各自独立会话上下文、独立工作目录与工程目录，运行期互不读写。**不互喂**中间网表、TOML/规格、布局坐标、错误清单或成品文件；题面未含的参考原件/答案不得中途单方投喂。**参考工具及其输出绝非 A 的底稿。**
  - **Agent 各自负责整图 + 01/02/03 + 真机串行**：A、B 各由一个负责 Agent（主代理）贯穿对整图负责，按 **01 规划与意图冻结 → 02 整图绘制 → 03 独立审查**（§4.1）推进，不按电源/MCU/接口拆并行绘图代理拼接口；01/02 可同执行者连续做但分别独立验收，03 换全新上下文。真机写入、宿主保存重载、原生导出**全程串行**（遵守 `bridge-real` 全局锁与单窗口纪律）。
- **每正式题独立双绘、首稿及失败封存后才评审**：岳点名的每道正式题都独立做一次 A/B 双绘（各自独立上下文与目录），**不要求先完成 C2 修图与 C3 审查后修改全闭环才允许正式双绘**（G11 只汇总初稿完整工程及分栏验证，见 `tasks/draw-line.md`）。双方**首稿以及过程中的失败/拒答/超时候选先原样封存**（目录快照 + SHA-256 清单 + 预算/耗时读数，失败件不删除不覆盖），随后才进入评审；后续迭代另存修订轮次，不覆盖首轮封存件。**首次独立成图率只计 Agent 自主完成的首稿，严禁人工代做、人工代改关键电气/布局或临题改工具/改引擎充数**；后续改进另计。
- **C 电气需求、D 视觉独审，再对原工程/互比**：
  - **C（独立电气与需求审查，全新上下文）**：只拿中立题面与冻结意图（或指定源网表）、双方封存工程导出的 `Protel2`/电气表，**先独立核查需求覆盖、功能完整性、逐脚连接一致性、NC、电源/地旗与隔离域**，写出 C 判读与拒因；不给实现者推理说明。
  - **D（独立视觉审查，全新上下文）**：只拿读图规格（S-01…S-22、P7 拒收清单）与双方**原生渲染 PNG**（整页+关键局部），**先盲写逐岛读图判读**再给视觉结论。C 不用离线 lint 代替 D 看图，D 不替 C 做电气判决；C、D 独立结论先各自封存。
  - **再对原工程与互比**：C、D 结论封存后，才与岳保留的原工程/参考原理图做三方对照（拓扑等价、选型差异、功能遗漏、可读性差距）及 A/B 互比，主代理复核后写 `ACCEPTANCE.md`。
- **独立拒因与退回**：03 与 C/D 各自独立记录拒因，执行者不得自签 `accepted`、不得拿另一方成绩或文字说明覆盖失败。状态沿用 `submitted` / `accepted` / `blocked` / `rejected` / `needs_user_decision` / `needs_more_evidence`（§4.1）；源或意图变从 01 重来，图纸变从 02 重来（重验 02+03），纯审查证据不足在 03/C/D 补证，新建修订不改旧记录。
- **可选同网表复测另计**：如需测「给定同一电气输入下的纯画法差距」，可另做**同网表复测**（给 A、B 同一冻结网表重画）。它单独编号、单独预算、单独分母，明确标为补充实验，**不并入自然语言/原理图主双绘的首轮/迭代指标**，也不冒充端到端泛化成绩。

### 3.6 题集切分防污染、指标记账与故障归因

- **按源项目分开发/回归/盲测**：题集按**源项目**为单位划分 **开发集 / 回归集 / 盲测集** 台账（记源项目标识、版本/哈希、题面 SHA、归属集合、首次接触时间与范围）。
  - **同源改名衍生不得跨集**：同源项目的位号匿名化、网名替换、参数/封装微调、并联支路等衍生题与原题同属一个集合，严禁跨集分配造成泄漏。
  - **看过的转回归**：任何题一旦被开发调试、提示词/流程改进、规则调整或示例引用看过，立即转入**回归集**，永不得再报作盲测。
  - **四题只回归**：既有 LDO、MCU、光耦、反激四题（713A/713B 与历史校准四题族）**只作回归集**防退步，不再作陌生泛化证据；旧「2–4 个代表题过三关即证 C1」门槛作废。
  - **P4 `10/30/5` 是未达参考、非已授权**：`10 个全新项目 / 30 模块 / 5 整板留出` 仍是未达成的 P4 参考门槛（`docs/roadmap.md` §4C），不是本版已授权扩投规模；实际评测题数与批次每次仍须岳点名批准。
  - **禁特判/坐标/模板/背题**：严禁按项目名/题型写项目特判、硬编码坐标或固定布局表、套针对特定题型背下来的模板，或把该题答案/走线写进提示词、skill、`PresentationSpec`；提示词与流程只允许写通用方法、读图检查单与工具用法。
- **统一指标（每题每轮可复算记录）**：
  1. **首轮完整成图率与迭代后完整成图率**：按 §2.1「能画」口径判定（真实可解析立创工程、器件/功能/连接不缺大块、非空白或只摆件；同时另列三关全过率，两者分开报；首次独立成图率严格按 §3.5 排除人工代做与临题改工具充数，后续改进另计）。**分母恒为全部派题数，包含失败、拒答、超时/中断与未验证题**；迭代率另报迭代轮次与预算消耗。
  2. **需求覆盖**：需求项/功能块/接口的 `满足 / 等价满足 / 漏项 / 做错` 计数与比例（附 C 证据）。
  3. **逐脚读数**：对冻结意图或源网表的逐脚/网精确匹配率、错网/漏网/跨多网脚数、显式 NC 与未提及脚区分（以重载后 Protel2 为准）。
  4. **干预**：题面外人工提示、纠错、代选器件或代写规格的次数与摘要（0 也显式写 0）；Agent 自主看图迭代轮次另记。
  5. **工具改动依赖**：本题依赖了哪些评测期新增/修改的工具或脚本（列 commit SHA 与文件）；目标是用未改引擎的现有工具画出，靠新改工具画出的结果单列，不与纯现有工具混账。
  6. **耗时**：总墙钟耗时、各阶段（01/02/03、C/D）耗时与模型步数/调用量（平台给 usage 则附）。
  7. **对照差距**：A vs B、A/B vs 原工程在需求覆盖、逐脚、三关与视觉维度（读向、分岛、标签旗标、密度、具体返工点）的差距，不用单一总分掩盖短板。
- **故障归因两类分账（先归因再动手）**：
  - **Agent 侧五类（改流程/知识/用法，不改引擎）**：① **需求**（需求提取漏/错、理解偏题意）；② **知识**（器件原理、脚号/极性、datasheet/封装知识缺或错）；③ **用法**（命令、契约参数、脚坐标/旋转/`SymbolProfile` 传错或未按手册用）；④ **反馈**（没看原生渲染、误读图面/回执、看到问题未修）；⑤ **流程**（跳 01 冻结/契约实测/重载/三关、硬凑编译器、未按主链迭代）。
  - **工具侧两类（只能走 §2.3 三步单独批）**：⑥ **真缺操作**（现有受守卫接口确实无法表达所需操作/画法）；⑦ **实现故障**（契约用法正确、最小输入下工具仍错算或崩溃的真实 bug）。判 ⑥/⑦ 前必须先排除 ①–⑤（尤其用法）并留最小复现真实回执；未获岳批准引擎批前只登记缺口、不改 `src/`。
  - **换新盲题验证**：流程、知识或工具调整后，**必须换未见过的新盲测题验证**泛化；只在原失败题调到绿只算该题修复/回归通过，且该题此后归入回归样本。

## 4. 长期单批开发流程（每个开发/校准/画图批必须走完）

### 4.1 三阶段串行换上下文（01 规划 → 02 执行 → 03 独立审查）

- 一个主代理贯穿整个任务，对最终交付负责（独立双绘时 A、B 各自的主代理互不共享上下文/文件，各自对己方整图负责，见 §3.5）；**不按电源/MCU/接口等功能模块并行拆绘图代理**（粒度太细会导致跨块接口与风格不对齐）。小任务可同一执行者连续做 01 与 02，但 01、02 的独立验收分别保留；**03 必须换全新上下文**，真机写入/重载/原生导出全程串行。
- **03 独立性与反自签**：执行者（01/02）只能交 `submission.json` / `REPORT.md` 并声明 `status: "submitted"`；独立验收者从零打开源与产物写 `acceptance.json`；主代理独立复验后写 `ACCEPTANCE.md`（或 `ACCEPTANCE.json` 摘要 + 结论）。写代码/画图的人不得给自己的产物签 `accepted`。
- 03 验收代理的输入边界（`boardwise-draw` §5B）：只给**中立源事实/网表、冻结意图、产物与渲染路径、规则文件路径、可复算命令**；**不拿实现者的推理过程与预期结论**；要求它**先独立看图和原件写判读，再打开 02 报告对账**，并主动**试图推翻**结论（推翻失败才写「复算一致」）。
- **标准目录结构**（跨阶段共享、随 git 分支保留的验收证据放跟踪的 `docs/verification/<批号>/`；原始工程容器与大体量缓存只放本地 `.tmp_<批号>/` 或 `evidence/<批号>/`，在文档中用行内代码引用路径、不写 Markdown 链接）：

```text
docs/verification/<批号>/
  PROJECT.md                 # 只由主代理更新：基线、当前阶段、已接受结论、未决风险、下一步（短而稳）
  REPORT.md                  # 主代理交卷报告（三关分开读数、范围、未做项、风险）
  baseline/manifest.json     # 输入路径、字节 sha256、源板/页 UUID、git base_sha、工具/二进制版本与哈希
  design/design-intent.json  # 01 冻结事实与设计意图（字段见 §4.2）
  decisions/ledger.md        # FACT / USER / DECISION / INFERENCE / ASSUMPTION / UNKNOWN / REJECTED 分栏台账
  stages/01-planning/        # TASK.md, submission.json, REPORT.md, acceptance.json, ACCEPTANCE.md
  stages/02-execution/       # TASK.md, submission.json, REPORT.md, acceptance.json, ACCEPTANCE.md
  stages/03-review/          # TASK.md, visual-first-notes.md（看图先行原始记录）, submission.json, acceptance.json, ACCEPTANCE.md
  metrics/                   # 可复算的测量 JSON（位号映射、逐脚对拍、碰撞/S-22 读数、findings diff；非工程容器）
  renders/                   # 选用的原生 PNG / 渲染对照图（可跟踪图像格式）
  scripts/                   # 可重跑测量/校验脚本（只读生产代码，只写隔离输出）
```

- **六种阶段状态与退回规则**：
  - `submitted`：执行者已提交，等待独立核验；`accepted`：本阶段必要项全满足且与原件相符（**只授权进入本阶段定义的下一步**，02 `accepted` 也只代表可送 03 审查，不代表已获准交用户）；
  - `blocked`：身份/版本/结构/检查器故障或前置阶段未放行；`rejected`：明确失败、变异逃逸或申报与实测不符；`needs_user_decision`：缺必须由岳/设计者拍板的电路或产品选择；`needs_more_evidence`：必查项缺失、有未解释 `skipped`/`unknown`/未启用项。
  - 退回新建修订（保留旧修订与失败证据），**严禁在原记录上把状态改成绿**：源或意图变化 → 从 01 重来；图面产物变化 → 从 02 重来（重验 02 与 03）；纯审查证据不足 → 03 补证重核。

### 4.2 01 阶段冻结清单（`design-intent.json` 必备内容）

1. **身份与来源指纹**：题面文本/参考原理图/源文件路径与 SHA-256（自然语言开放题无外部源网表时注明「以本条冻结期望电气表为对拍基准」）、board/schematic/sheet/page UUID、`projectUuid`；若目标为活页，以当前 live `doc.list`/`sys.identity`/`preflight` 读数为准（`plan.target.pageUuid` 不作身份）。
2. **电气事实与脚状态三分表**：期望器件与网成员（开放设计由需求/资料提取后冻结为本题期望电气表，指定复现取源 `CircuitSpec`）、网络 `class`（`power`/`gnd`/`signal` 等）、等价选型依据与 `assumptions`；**显式 NC、未提及脚（未在网表中说明）与已知切片外脚分列**，严禁把未提及脚混成显式 NC 或反过来打叉。
3. **符号与 profile 实测凭据**：每件的 C 号 / `deviceUuid` / `symbolRef` / 单元号、实测 `SymbolProfile` 来源（页 uuid、探针 ID、量法 `getAllPins`/`sch.component_pins`/`bboxIds`、姿态、SHA-256）；标记任何借用/继承 profile 为未校准替身，禁拿替身落真机。
4. **极性与脚序证据**：二极管 K/A、LED、桥堆、光耦输入输出侧、变压器绕组与同名端、连接器脚号的资料来源；**01 冻结前用审查线规则/符号核对先扫一遍源网表脚冲突**，发现源设计疑点登记 `needs_user_decision`，不擅自改源网表。
5. **功能拓扑与读向**：`group`/`blocks` 划分、`core` 与附件归属（`owner`/共享脚）、主信号/功率链与阅读方向、跨岛信号边界（哪些走标签、哪些必须合岛连铜）；每个拆/合岛写清三句话：**功能理由、空间/信号关系、预期图形结果**（禁止写「这样编译能过」）。
6. **电源/地旗与标签显式名单**：显式列出 `power` 旗网络名单与 `ground` 地网络名单（不靠名字猜，防自定义高压轨如 HVDC 被当信号打标签）、成对支路一致性约束、信号标签白名单与禁标签网、标题栏禁地与图幅。
7. **隔离域与风格硬约束**：高压/低压分区意图（隔离带两侧不穿插）、隔离地网禁共地约束（不同地网不共享旗标/竖干）、`textPlacement`/文字禁隐藏规则、用户锁位（如有，注明是锁定姿态还是锁定网格）。
8. **审查基线（C3 任务必填）**：修改前基线 `Finding` 列表（规则 ID、位号、脚/网、严重度、证据哈希）与宿主 DRC/ERC 基线计数，作为修改后对比的锚。

### 4.3 六节派单书与 Swarm/子代理硬约束

所有派给子代理或 `swarm_board` 的任务书**必须写全六节，禁止写短派单**（`AGENTS.md` §开发运行边界 4）：

| 节 | 必写内容 |
| --- | --- |
| **① 前因后果** | 本批从哪来、上一批卡在哪句、原始拒因/回执原文、为什么现在做；已核实的路线依据（文件相对路径 + 行号） |
| **② 当前树状态** | 主仓 HEAD / 任务 worktree 绝对路径、任务分支名、`base_sha`（`swarm_task.py claim` 产出）、工作树是否干净、他人未提交改动归属 |
| **③ 文件域与禁触清单** | 唯一允许新建/修改的文件（写入 `.boardwise-task.json` 的 `allowed`，与所有 active 任务零重叠）；逐项列出禁触目录/文件（他人改动、历史证据、`tests/fixtures/` 既有夹具、`outputs/011e*` 等）及损坏后果；共享热文件 Integrator 单写 |
| **④ 交付物与验收** | 具体产物路径、断言钉住什么因果项、**至少在 2 个指定变异下先红**（说明哪些断言在变异下仍绿、如何检验非空转）、真机/离线适用范围 |
| **⑤ 纪律与红线** | git 写权限边界（Worker 只白名单小批 commit、禁 `git add -A`/`add .`、禁提交 `.boardwise-task.json`）、删除进回收站、禁 `git checkout --`/`git restore`/`reset --hard`/`clean`/`stash`、禁调参凑过、禁跑未授权全量、R1–R3 真机身份与白名单 |
| **⑥ 预算与交卷格式** | ≤40 步或 30 分钟（主代理每批 ≤60 模型步骤）；交卷必须带**实测读数原文**（命令 → 汇总行 → 差异与变异结果），结论 ≤2000 字，详细日志落盘给路径；平台给 usage 则附 input/output/cacheRead/cacheWrite |

- **Swarm 机器纪律**：
  - 并行写任务先 `tools/swarm_task.py claim` 认领非重叠白名单；账本、互斥锁与 pytest 全机槽统一用主仓 `.boardwise_swarm/`（跨 worktree 同一物理路径，DSH 受限令牌可写），禁止用各 worktree 私有路径或各设 `BOARDWISE_HOME` 拆散全机锁。
  - Worker 只用 `tools/swarm_task.py run-tests` 跑 `allow_levels` 内测试（默认 L0/L1）；L3 须任务含 `L3` 权限并占全局锁，且仍受全量授权闸约束。
  - 真机/bridge 命令只走 `lock-run --name bridge-real` 全局互斥锁且任务 `allow_bridge=true`，遵守 R1–R3。
  - 交卷必须 `tools/swarm_task.py closeout` 返回 `ok=true`（账本转 `ready_for_integration`）并给 commit SHA 区间；**有未提交尾差一律不算完成**；Worker 禁自行 merge `main`、禁 push、禁 `--no-verify`、禁改共享热文件（`TASKMAP`/`PROGRESS`/`handoff`/`roadmap`/`SCHEDULE`/`SKILL`/`AGENTS.md`）。
  - 子进程与探针纪律：一次性探针/变异脚本单进程（禁 multiprocessing/线程池 fan-out；非并发不可时子进程 <4 且总时长 <30s）；长命令显式设 timeout；交卷前收干净自己起的 daemon/watcher/后台 pytest，并核对 bridge daemon 没被误杀或误重拉。
  - 集成与回收：只有主代理/唯一 Integrator 把任务分支合入本地 `main` 并跑 L2/集成锁验证；已合入 `main`、工作树干净且无独有未备份证据的任务 worktree 及时按回收站流程回收；未合入或他人 worktree/分支逐次经岳批准。

### 4.4 交付三关与真机持久化闭环（缺一关只能写「未验收」）

机器闸、逐脚连通闸、原生独立视觉闸**互不替代**，交卷报告必须分三栏给读数，附 P44 功能关系四项（P1 宿主脚组与支路关系、P2 本地旗簇归属、P3 绕行/可见连接、P4 功能子组对齐；距离与跨度只作诊断，不设新阈值）：

#### 第 1 关：自审与机器闸

- **`.eprj3` 离线工程路线**：官方 `lceda-pro.exe format validate --file <abs>` 必须 **`ok=true` 且 `error=0, warning=0`**（`lceda-pro.exe` 只在 **Medium 完整性进程**运行，Low 完整性 shell 跑会失败；单文件跨工程引用产生的 `REF_UNVERIFIABLE` info 可接受但单列）；文件前缀包含所用旗标符号的库文档块（`SYMBOL`/`DEVICE`）；几何铁律见 §7.2（旗 `Name` 显式绝对坐标、5 网格、标签贴桩）。
- **Gate 1 离线核对**：`boardwise draw eprj3 audit-page <page.esch2> --expected-nets <nets.json> --expected-nc <nc.json> --sheet-attrs <attrs.json> --json <out.json>` —— 必须 `expectedNetlistChecked=true` 且逐脚并查集与期望一致；不传 `--expected-nets` 时 `ok=True` **不等于网表核对过**。标题栏用 `core/pageframe` 从 sheet attrs 实测的矩形（700×180 `TABLE` 尺寸体系，不是老 `layout.TITLE_BLOCK` 320×100）。
- **LayoutPlan/编译路线**：若用 `draw compile` 出草稿，需 `ok=True`、`readability.check` hard=0、声明文法 `check_grammar` 无未解释违规；显式跑 S-22 沿脚轴首段检查与文字框碰撞检查（`ok=True` 不自动覆盖 S-22）。
- **活页 `draw lint`**：`boardwise draw lint --project "test v4" --page <uuid> --netlist ...`（给网表才会运行 3 条仅网表谓词）；必须核对 `skipped` 为空才准写 `0E/0W/0I`——没传 netlist 时 3 条 L12 谓词静默未跑，**沉默不算电学一致**。

#### 第 2 关：源网表逐脚连通对拍 + 持久化闭环

1. **外部源对拍**：从宿主导出 `Protel2`（`eda.sch_ManufactureData.getNetlistFile(..., "Protel2")`，大字符串切片读取防截断）或 `sch.netlist`，**按本页 Unique ID / 组件映射过滤**（宿主网表是工程级，其它页同名网的脚不算本页 extra，也不能漏本页脚）。期望基准：指定复现题取源网表，自然语言开放设计取 01 冻结并登记的期望电气表（画后不得改表迁就图纸）。判据：期望网成员集合 100% 精确相等、显式 NC 不在多脚网、未提及脚按 01 合同处理、0 脚跨多网、0 意外多脚自动名网、业务位号集合相等。
2. **保存后身份防改名**：宿主保存时可能为全工程唯一性给器件重新编号——保存后按坐标 + rotation + mirror 建映射，并用组件 `UniqueId` 与 Protel2 组件段交叉确认一一对应；拿保存前位号表直接比对会误判漏件。
3. **错网负控（防恒绿对拍脚本）**：每轮独立对拍至少做 1–2 项错网变异（把某脚本内期望成员改到别网或删一脚），对拍器必须判 FAIL，恢复后 PASS。
4. **可见物理连接与实线可追性**：除电气分区外，报告关键功能链（如功率主链、反馈取样链）能否沿图面连续导线追踪，标明哪些段靠同名标签/旗标跳读；防「补同名标签糊弄成员数」（068Q 变异教训）。
5. **持久化硬闭环（`AGENTS.md` §0.4）**：**真实动作写入 → 宿主保存 → 关闭并从磁盘重新加载 → 重载后宿主 Protel2 逐脚对拍通过 + 原生渲染 PNG 亲眼核对**。少一环只能写「未验收」。
   - `doc.open` 只是把已有标签切到前台，**不从磁盘重新加载**（`docs/draw.md:417`）；bridge 黄金回放/`draw` 自身的 `sch.doc.save` 最高只到 `saved_unverified`。
   - **独立 `.eprj3` 工程重载路径（优先）**：关闭宿主中该测试工程（或页）→ 确认磁盘文件已写入（覆盖前做时间戳目录备份 + SHA-256 清单）→ 重新打开工程从磁盘加载 → 核对 `projectUuid` 与页 uuid → 激活目标页并等就绪（约 1.2s，防未激活页导出挂死，坑 23）→ 导出 Protel2 与原生 PNG 复核。宿主可能重序列化前缀库文档，**不拿同步后 `.esch2` 字节不变当验收**。
   - **活页 bridge 修改路径**：在已授权测试页保存后，按宿主可行方式关闭页/工程并从磁盘重开（EDA 已存盘时须关整工程重开以防缓存覆盖，写前确认无人在窗口编辑该页），重开后再读坐标/UniqueId 与可见标记确认非内存旧视图。做不到关闭重载就如实记 `saved_unverified` 并写「未验收」。

#### 第 3 关：原生渲染 + 独立盲读 + 主代理亲看

- **用对渲染通道**：验收图用文档渲染（bridge `export.render` 或宿主 `getExportDocumentFile` PNG/SVG）；`getCurrentRenderedAreaImage` 视口截图返回缓存帧，**不作验收证据**。多页工程返回 zip 时按页解出核对。外部参考工具的自带 `render` 只证明该工具自带软件渲染器效果，**与立创宿主原生渲染分开记**。
- **独立视觉执行顺序**：
  1. 派**全新上下文** critic：给中立源拓扑/网表与规则规格 + 原生 PNG（整页 + 关键局部等比例放大图），**先盲写逐岛判读**（不看实现者说明）再核对；
  2. **主代理亲自用视觉工具打开 PNG 亲看**（全图 + 必要局部），不转述 critic 文字冒充亲看。
- **视觉判据清单**：逐岛四问（① 什么功能归哪岛 ② 同类/成对支路是否同向对齐等距等桩、标签贴自己的脚 ③ 有无多余拐点/绕线/跨网穿越/脚尖急折 S-22 ④ 读写方向与文字方向一致、标签贴载体）+ S-01…S-22 与 P7 拒收清单（重点：岛内短网不误打标签、桥堆方向、反激主功率链与反馈读向、成对地旗对称、连接器间距、电阻无故折线、5V→3.3V 顺序与岛距、标题栏禁地与下方留白）+ 岳 4B 人话审查（一眼像什么拓扑、高低压能否分辨、核心在主环吗、哪个具体器件难看、与人类参考差在哪一维）。
- 任一问答不上来 → **候选判废**：保留产物与判废理由到证据目录（`.eprj3` 容器留本地 evidence，跟踪目录存判废结论与渲染图），不端给用户。给用户最终只交**通过的图本身 + 必要说明**（4B：内部审图意见是返工依据，不拿指标表糊弄用户）。

### 4.5 变异验证与证据真实性（防空转测试）

- 改动生产代码或关键验收钉时，必须做 **≥2 个独立有效变异**：
  1. `cp`/`Copy-Item` 备份原文件到本批 `.tmp_<批号>/` 并记录 SHA-256；
  2. 做精确因果变异（如删掉新加守卫、把目标条件改成反值/`False`）→ 运行对应测试**必须红**（且红在目标断言上；若变异后仍绿，说明测试空转，**必须补测试而不是放行**）；
  3. 用备份字节恢复（禁 `git checkout --`/`git restore`/`git reset --hard`）→ 核对 **SHA-256 与备份前完全一致** → 复跑确认绿。
  - 脚本内嵌套调 pytest 子进程时显式 `encoding="utf-8", errors="replace"`（Windows 中文 GBK 默认解码会在 pytest 输出中文断言时抛 `UnicodeDecodeError`）；用 `try/finally` 保证字节恢复。
- 证据不可改写：历史 `evidence/` 失败候选保留原判废结论，不重命名成通过；若获批引擎修复导致历史重放几何变化（如 `55df44a` 后的 548P126），按合同把本地 `PROVENANCE.md` 标 `not-replayable`、保留历史 `geometrySha256`、刷新当前 `engineSha256` 使 `test_620a` 成立，同时让 `test_618` 对应合同红如实披露待岳裁定——**绝不改测试断言掩盖**。

## 5. 真机安全、保密、git 与测试治理（执行速查，不替代 SOP 原文）

### 5.1 真机身份与白名单（R1–R3 + V4 口径）

- **V4 是唯一在线宿主目标**（V3 3.2.x 已停止支持，`.epro2`/`.eprj2` 容器格式离线读取保留）。
- **默认可写白名单只有 V4 `test v4`**（`doc.list` 报 `/test v4` 或 `test v4`），且必须同时满足：当前任务书/岳**逐字点名授权**该目标与该页 + R1 身份全项命中（工程名 + `projectUuid`/页 uuid + 页特征）+ `pageUuid` 随写携带。`test`/`test2` 是 V3 老工程，默认不在白名单，须显式 `BOARDWISE_WRITE_PROJECTS` 放行；`boardwise` SKILL §4 列名的禁地与一切真实工程永不写。目标找不到或不符 → **停下来问（R3）**，不自行替换工程或页面。
- 申报事故（R2）先用 R1 同套证据（工程名/uuid/磁盘结构/审计日志）重建现场，证据不足只报「异常待裁」。
- bridge 操作前 `boardwise bridge status` 核在线窗口（多窗口用 `--project` 或 `--instance <windowKey>` 精确寻址，防窗口未报名坑 50 与焦点双层不一致坑 1）；写动作全部在 `tools/swarm_task.py lock-run --name bridge-real` 锁内串行。
- 宿主删除慢且行为特殊：一次只删单个 part id（批量常返 `false`，坑 52）；超时或 `false` 不代表没删——**先回读计数确认下降，绝不盲重发**（坑 10/46/53）。断点续画先回读前缀，从失败索引起用受守卫单动作接口续，不重建器件（§5C.6）。

### 5.2 保密红线（四道闸不可绕）

- **R4**：`.epro2`/`.eprj2`/`.eprj3`/`.epru`/`.esch2`/`.epcb2` 等工程容器及派生改名副本（`.bak` 等）**永不 commit**。
- **R4b**：公开产物（commit message、任务书、文档、测试名、release notes）里公司板只用 `PCB1`/`PCB2`/`PCB3` 匿名代号，能反推客户/产品/关键型号组合的标识零出现。
- **网络查询最小披露**：`lib pull` / `parts` 查询只发单个 C 号或单个 MPN，不带位号、网名、工程名、电路功能。
- **提交说明与发布文案**：过 `commit-msg`/`pre-commit`/`pre-push` 保密钩；release notes 用公开口吻（无「我/我们」、无内部人物与进度语气）。**严禁 `--no-verify`**。

### 5.3 git 分区纪律（岳 2026-12-22 晚定）

- **主代理 / 唯一 Integrator 本地 `main` 提交与合入**：
  1. 先确认 staged 清单干净准确，只 `git add <具体文件>`（禁 `git add -A` / `git add .`）；
  2. 运行 `.venv/Scripts/python.exe tools/check_git_governance.py --approve-main-commit --note "<岳批准内容说明>"` 签发一次性令牌（15 分钟 TTL，绑定当前 HEAD 与精确排序暂存列表）；
  3. 立即 `git commit`（钩子校验 HEAD 与暂存清单完全匹配后核销令牌；提交后若还要改文件须重新走令牌）。
- **`push` 到远端一律逐次经岳批准**：已批准的具体单次推送方案（如本次约定的归档 tag + `--force-with-lease` 收敛）按批准范围一次执行，不推而广之。强推前必须先留归档 tag/bundle，且用精确期望值 `--force-with-lease=refs/heads/main:<expected_remote_sha>`，推前先 `git ls-remote` 核远端未变。
- **Worker**：只在派单任务 worktree 非 `main` 分支按 `.boardwise-task.json` `allowed` 白名单小批 commit（禁提交 `.boardwise-task.json` 本身）。
- **任何分支禁**：`git checkout --`、`git restore`、`git reset --hard`、`git clean`、`git stash` 动他人或本批文件（恢复一律用事先 `cp` 备份 + SHA-256 核对）。

### 5.4 删除一律进回收站（100%，无例外）

- 明确禁止 `rm`/`rm -f`/`rm -rf`/`unlink`/`Remove-Item` 等任何直删命令——包括临时目录、pytest basetemp、变异备份、废弃产物。
- 标准 PowerShell 回收站写法（在 `tools.pwsh` 或 Windows PowerShell 中执行）：

```powershell
Add-Type -AssemblyName Microsoft.VisualBasic
# 文件：
[Microsoft.VisualBasic.FileIO.FileSystem]::DeleteFile('E:\abs\path\file', [Microsoft.VisualBasic.FileIO.UIOption]::OnlyErrorDialogs, [Microsoft.VisualBasic.FileIO.RecycleOption]::SendToRecycleBin)
# 目录：
[Microsoft.VisualBasic.FileIO.FileSystem]::DeleteDirectory('E:\abs\path\dir', [Microsoft.VisualBasic.FileIO.UIOption]::OnlyErrorDialogs, [Microsoft.VisualBasic.FileIO.RecycleOption]::SendToRecycleBin)
```

- 长路径目录若直接送回收站失败，**先同盘 `Move-Item` 到短暂存路径**（如 `E:\boardwise\.tmp_rec_stage_xxxxxxxx`）再执行上面的 `DeleteDirectory(..., SendToRecycleBin)`——**绝不在失败时改用永久删除兜底**。
- **worktree 清理顺序**：① 逐 worktree 查 `git status --porcelain`、核对独有未跟踪/ignored 备份与未合入提交（需要留痕先打 `git bundle` 或 tag 备份并校验）；② 把目录送回收站；③ `git worktree prune -v` 清元数据（**不用 `git worktree remove --force`，不用 `rm`**）。删分支仍需岳批准（本批已获岳点名批准删的分支照办，其余逐次问）。
- **未跟踪/ignored ≠ 可回收**：验收证据目录（如 `docs/verification/` 下未提交证据）、包管理 lockfile 不属于临时垃圾，不扔；锁文件（`.checkup.lock` 等）先核实持有 PID 已死再清。

### 5.5 测试分级与 pytest 参数红线

- 先查 `.venv/Scripts/python.exe tools/release_check.py report`。按改动影响面选级：L0 `quick` 点名用例；L1 `focused` 覆盖受影响模块/合同/声明钉/必要变异；普通补丁默认 L2 `release`（过 `release_check.py release`）；L3 `full` 留给明确授权的阶段集成/大版本。
  - 实测备注：`tools/release_check.py focused <targets...>` 在部分版本一轮只执行第一个文件目标——需要一次核验多个文件时，逐文件调 `release_check.py focused <file>`（留轮次记录），或用下述合规 pytest 命令一次跑点名列表。
- **pytest 命令红线**：
  - 必带独立 `--basetemp=.tmp_pt_<批名>`（DSH 下只能落工作区内，多前场各用各目录）；
  - 默认 `-n 6 --dist loadfile`（单 run 上限 6，**禁 `-n auto`**、**禁 `-n >6`**、**禁 `--dist load`**，后者拆散同文件测试会弄死审计序；单进程探针可用 `-n 0`）；
  - 同一版本第二次及以后 L3 全量必须岳逐次明确批准（中断也算次数），禁传 `--approve-repeat`、禁换目录直调 pytest 绕过；
  - 环境修复后只用 `tools/release_check.py retry-failed <轮次>` 或点名失败/关联文件复测，保留原始失败记录，不把聚焦通过写成全量通过；其它线既有红核对基线按归属披露，不藏不陪跑。

## 6. 文档单一事实源与防沉积治理

- **各归其位**：本文件只写长期流程、边界、验收门与稳定经验（原位更新当前事实，**不叠日期补丁段、不堆批次流水**）；批号索引状态由 Integrator 写 `tasks/TASKMAP.md` 一行；当前派单队列写 `tasks/draw-line.md`；状态快照写 `docs/handoff.md`；批次任务书与详细读数写任务目录或 `docs/verification/<批号>/`；大段历史原文移 `docs/archive/`（git 跟踪）。
- **核心文档行数棘轮**（改前看 `tests/test_agent_governance.py` 与 `tests/test_doc_wave1_pins_cleanup.py` 最新值）：当前上限为 `docs/draw.md` 600、`docs/draw-agent-assets.md` 320、`tasks/draw-line.md` 140、`tasks/SCHEDULE.md` 200、`tasks/TASKMAP.md` 650、`docs/handoff.md` 160（且只能有一个 `## 当前状态` 标题）、`docs/roadmap.md` 320。
- **同步 SKILL 双副本**：`.agents/skills/<name>/SKILL.md` 与 `.kimi-code/skills/<name>/SKILL.md` 改动后必须 `cp` 字节复制同步（测试逐字节比对，禁手抄两份）。
- **声明钉与反沉积元测试**：
  - 新增/修改 load-bearing 命令、合同或行为声明时，同批更新 `docs/draw-agent-assets.md`（涉及资产盘点时）与 `tests/test_doc_claims.py`（或对应专门钉测试）的机器可验钉；引用的行为测试函数必须真实存在。
  - **禁止新增跨 ≥3 个 `.md` 齐刷文案循环**（`test_no_new_multifile_md_stuffing_test_loops` 只减不增）；**禁止在现行 `handoff.md`/`roadmap.md` 上新增字面量 `assert ... in` 钉**（`test_no_new_literal_pins_on_live_handoff_or_roadmap` 只减不增）；禁止正向钉「混合未提交 / 未 commit」。
  - 文档里的 Markdown 链接目标必须真实存在且被 git 跟踪（`test_doc_wave1_pins_cleanup` 等检查）；`evidence/`、`outputs/`、`.tmp_*` 本地产物路径一律写**行内代码**，不写成 Markdown 链接。
  - 文档里不得写出 CLI 未注册的 `boardwise <cmd>` 形式命令（`_mentioned_commands` 测试会扫）；写工作单/修改操作时核对 `cli.py` 实际注册名（如 `edit plan --move` 是 `edit` 子命令而非 `draw` 子命令）。

## 7. 压缩后速查知识库（参考工具结论与几何格式硬事实）

### 7.1 参考工具 `easyedatool` 0.3.1 结论与取舍（不必每次重读逆向原包）

- **本体**：闭源 Rust 静态单文件 `easyedatool.exe`（v0.3.1，36,623,872 B，SHA-256 `639941244fe28529b194dbd7e31a8bf5833a0bf509c946cf9c29263c06480991`）；仓库 `D:\dsh\pcbclitool-re`（exe、`tool/easyedatool/SKILL.md`、`src/skill/references/` 与 `exp/tools` 黑盒实验脚本）。
- **本地逆向资料（外部只读）与证据等级**：
  - `D:\dsh\easyedatool-analysis\re\ghidra-r02\`：72+4 个函数的 Ghidra 伪代码与 10/11/20/21/30/31/32 阶段报告（`[A]` 级可指地址/字节，只覆盖 `app/gen/schematic.rs` 布局与出线局部）；
  - `D:\dsh\easyedatool-analysis\docs\01–09`（同 `re-bundle\docs\`）：**早期黑盒综述，部分结论已被 `re/` 推翻**（如「pin1 永远朝核心」已更正为「共享网所在脚朝核心」、README 自称「未反编译」已过时），只作线索；
  - `D:\dsh\easyedatool-re-bundle\`（比 `D:\dsh\easyedatool-re` 更全，2026-12-13 19:39）：**定稿五模块索引** `modules/01-geometry`（坐标/旋转/映射）与 `02-symbol-text`（符号体/四类文字锚）、`03-write-side-effects`（写入面/SchOp/副作用）、`04-protel2-page`（身份与单页过滤）、`05-types-tests`（schema 与 40 条未闭环清单），先读 `SOURCE-NOTES.md` §5 更正记录与证据分级 `[A]/[D]/[M]/[I]/[U]`。
- **机制要点（已核实部分）**：
  - `gen` 单次直通确定性生成（6 件 22ms、20 岛 186ms；固定 `[project].time` 字节复现），无 A*、无重排迭代；`[schematic] layout` 只有 `pages`（默认）与 `build.py` 两个模式（代码唯一真分叉 VA `0x140BA45FC`）。
  - `ic=true` 是核心唯一显式开关（芯片与连接器）；附件 = 非核心且恰好一脚接核心网，**承载共享网的脚朝核心**（右附件 rot0、左附件 rot180），核心恒 rot0；归属不看声明序（反例 A/B/D 零变化）。
  - 行距恒 40、直连横距 20、车道步进 10、干线支线 20、串联链直连 10、附件脚到旗恒 10；坐标 `round(x/10)*10` 吸附；碰撞谓词是包围盒 + 20 边距 + 10 步进。
  - `pages` 只给「核心↔本岛附件」的一根绘制根网络画正交 T 实线树；**跨核心/跨岛不连铜走标签，同网多核心脚只一棵树其余 30 短桩+标签**；普通信号实线根 = 引脚数组首元素（`S_BASE`/`S_ORDER`），GND/VCC 等首末选择另有分支；电源识别内置只有 GND 与 VCC/VDD/VIN/VBUS 等，**其它电源名（HVDC、SEC_12V 等）必须写进 `[schematic] power`/`ground` 名单**否则落标签。
  - 全库 127 份模型统计：880 个 `WIRE` 组仅 1017 段 `LINE`（平均 1.16 段）、365 组带标签、273 旗、仅 11 个 T 结点——**它靠把难连的网换成短桩标签获得干净图面，不是靠连出复杂铜网**。
  - 文字：脚名/脚号偏移相对本体边 `E` 为 `name_x = E−3.7`、`number_x = E+0.5`、`y` 分别 `+5.915`/`+0.915`（复刻立创库约定，`[M]` 与库符号互证）；**二端件位号与值横排同一行**（不符我们 S-20 默认）；**位号放不下会自动隐藏并只报计数**（违我们 S-21）；**岛框间距恒 20**（不符 S-02 岛间 ≥100，且盲读曾把框线误认作导线）；出线长度按字符数而非字形宽（渲染器用真字体 Arial，可能不够宽）。
  - 局部修改：逻辑改无独立 CLI，改 TOML 重 `gen`（`--schematic-only` 保 PCB 文件，沿用 Unique ID 未实测 `[U]`）；手改存 `layout.toml` `[sch]`（存位姿与 `wire` 折点，重 `gen` 照人手画法优先并做增量对账，外部改过告警，但细节未实验 `[U]`）；HTTP `/api/edit/sch` 的 `SchOp` 16 变体名与元数为 `[A]`（`Move/Caption/Turn/Mirror/Wire/Cut/Delete/DeleteWire/Tidy/Label/Power/Swap/Rotate/Many/ToPage/Frame/Text`），字段结构多未知、`/api/edit/*` 写后回读未测 `[U]`。
  - 质量闸：无官方 `format validate`；`check` 比自家原理图↔PCB 同源一致，**不比外部源网表**（只有 `orcad`/`altium`/`import` 导入路径对源网表自检）；`--no-drc` 连 `gen` 的 ERC/hookup 都跳；`erc --pins` 默认关、`levels` 可设 `ignore`；`pages` 的「出图框0/压标题栏0/重叠0」只是提示不改几何不拒写。亮点纪律：`review` 按内容哈希记已审、改动即失效；「未启用」明示不拿 0 充数；逐命令钉成功输出串；写操作 dry-run 默认；人机互斥（人改时写命令拒、续前读 `edits.log`）；EDA 写文件「关页/关工程 → 写 → 开页重载确认」（`eda.md:7-23`，禁 `setDocumentSource`）。
- **关键对照教训（已查实，防止误读旧报告）**：
  1. **068D1c / 068Q 对照被适配器污染**：当时生成的参考 TOML 把电容、电阻、二极管的 `ic` 也写成 `true`（见本地 `evidence/068d1c/fixed/ldo/base/design.toml`），导致所有 R/C 都成了核心、彼此只走标签，才有了「0 弯、全横线、整网实线 0/24」的退化结果——**那不代表参考真实 `pages` 树水平**；但即便退化输出在盲读中也赢了当时 boardwise 编译器的 LDO/MCU/光耦图（我们线压字/穿引线/多弯），说明「干净可读 > 强行多连铜但乱」。
  2. **12-22 Agent 22 张视觉 PASS 离线页不是原生/生产成果**：手写坐标拼 `LayoutPlan`（`draft.py`），用简化灰框符号（变压器无绕组与同名端、光耦无内部图元、文字锚非原生、`min_text_gap=0`），未落宿主；证明 Agent 语义摆位有效，不证明工具链已具备生产能力。

### 7.2 `.esch2` / `.eprj3` 与立创几何/身份硬事实速查

- **行与文档结构**：`.esch2` 是逐行 `<meta-json>||<payload-json>|`；`payload` 可能是空 `{}`（解析判空，计数不计空 `ATTR`）；按 `DOCHEAD` 切文档，`doc0` 通常是图框（含 `TABLE`），最后一份 `docType="SCH_PAGE"` 是页文档，中间是去重 `SYMBOL`/`DEVICE`/封装文档。页内图框也是一条 `COMPONENT`，census 要排除图框（按 `Global Net Name` 分旗、再排除图框判业务件；`ATTR["Device"]` 旗标也有，不能当业务件判据）。
- **导线/标签/旗标**：`WIRE` 只有 `zIndex`，几何在 `LINE`（`lineGroup` = `WIRE.id`；一个 `WIRE` 可有多段 `LINE` 和共享端点 T；**合并 Line 的点表不能直接当 polyline 相邻点连线**，防造出不存在的斜跨短接）。网络标签是 `WIRE` 的 `ATTR key="NET"`（`value` 为网名，`x/y` 非空才可见），**不是 `TEXT`**。旗标是带非空 `ATTR key="Global Net Name"` 的 `COMPONENT`；`sch.geometry` 里 `netflag.Component.name` 是**字形名**（如 `Power-5V`/`Ground-PGND`）不是网名（坑 51），网名读 `Global Net Name`/`Net`/`Name`。
- **移动旗与网格铁律**：离线改 `.esch2` 移动旗 `COMPONENT.x/y` 时，必须同步把它的 `Name` `ATTR.x/y` 写成非空绝对坐标（`x/y=null` 会让字留在旧位置而横杠移走；`eprj3gen.sync_flag_name_attr` 按 GND/Power 规则处理并跳过非 0 旋转/镜像等未支持形）；`LINE` 端点、旗锚、标签坐标取 **5 的倍数**（原生网格 5，防 `NETOBJECTONGRID` 警告）；标签电气归属看 `ATTR.parentId`，移动 `x/y` 不改电气但**必须把标签放在自己的导线短桩外端点旁**（不要掉到行间空档），且 `createNetLabel` 离脚会被宿主补 stub 导线（坑/03 模块二进制消息互证）。
- **单位、Y 轴与旋转**：立创图纸 1 单位 = 10 mil = 0.254 mm。`.epru`/`.esch2` 存储坐标 **y 向下**（页 `y ∈ [-H, 0]` 附近，首行框顶 A4 `-800`），boardwise 文件/画布空间 **y 向上**（`stored_y = -canvas_y` 只在 parser 边界取负一次，`draw.md:129-141`）。编辑器 API `rotation` 与文件/LayoutPlan 角方向相反，统一走现有 `editor_pose()` / `_editor_rotation` 转换对；`transform_point` 先旋转后镜像（坑 29）。`PIN.rotation` 在符号 `PIN` 记录里是 y 向上「从连接点指向本体」的角度（左 0 右 180，GND 常为 270）；`PART.BBOX` 的顺序和 y 约定在不同来源不一致（参考内置 `GND` BBOX 与横线坐标符号相反），读时 `min/max` 归一并核 `POLY`/`RECT`。
- **契约先实测（`AGENTS.md` §0.5）**：向子代理下发引脚坐标、旋转角或脚号归属前，必须在真实宿主采样/回读（`sch.component_pins`/`getAllPins`/`sch.geometry` `bboxIds`）核对。90/270 旋转与 `isMirror` 复合在参考 134 份实验里几乎无样本（参考实例全 0/180、mirror false）——**严禁拿参考包未测的 90/270 或 mirror 公式直接落真机**，一律以 boardwise 自身真机校准公式与回读为准。
- **身份四元组**：区分符号看 `ATTR key="Symbol"`（符号文档 uuid），`partId` 常是共享占位 id 不能当唯一键；`Unique ID`（`gge…`）只挂在真实业务器件上（旗与图框通常无），编号与 `ticket` 同序而非声明序；保存后位号可能被宿主重编号，映射用坐标+rotation+mirror+`UniqueId` 交叉。`.eprj3` 页层级 `profile.schematics` → `profile.sheets`（`schematic_uuid` + `zIndex`）；`DOCHEAD.uuid` 与 sheet uuid 的关系用前实测不猜。

### 7.3 当前命令面速查（用前以 `cli.py` / `docs/draw.md` 实际注册为准）

- `boardwise draw` 12 个顶层子命令：`preflight`、`compile`、`plan`、`apply`、`discard`、`lint`、`propose`、`move-propose`、`islands`（`propose`/`apply`）、`v4-facts`、`explain`、`eprj3`。`edit`、`lint`、`pintable`、`validate` 是同级命令（`edit plan/apply/preview` 属于 `edit`）。
- `boardwise draw eprj3` 4 个子命令：`audit-page`、`grid-audit`（只读）与 `sync-flags`、`snap-grid`（必填 `--out` 新文件、拒原地覆盖，`--json` 放在子命令之后；父 `draw` 无 `--json`）。`eprj3gen` 模块层另有 `ensure_flag_library_blocks` 和 `plan_label_placement`（尚未接 CLI；接 CLI 或改 CLI 参数须走 `tasks/shared-platform.md` 集成锁，同步 `contracts/cli/v1.json` 与文档钉）。
- DSH 绘制工具：当前主链落图/局部 apply 靠仓库 CLI（`draw apply` 或 `edit apply`）或隔离 `.eprj3` 工程路线，DSH 插件的离线 `boardwise_draw_*` 只做离线草稿与检查。

## 8. 阶段门（Phase Gates）与当前阶段指针

本文件不记录每批流水；只定义阶段门与退出判据，当前所处阶段与下一步由 Integrator 原位更新下表「当前状态」一列，并在 `tasks/draw-line.md` 同步。各阶段内任何新拓扑实测、真机写入、引擎缺口修复、题集扩投、发版与 push 均仍须岳按 §2.1 与 §2.3 单独授权。

| 阶段 | 目标与范围 | 退出条件（全满足才进下一阶段） | 当前状态 |
| --- | --- | --- | --- |
| **Phase 0：路线归位与校准实测** | 长期流程文档落地；丙（无污染校准对照实测 `ref-calib-1226`）取得参考工具与 boardwise 在初稿、局部修改上的干净对照读数；由岳裁定 C1 路线 | 丙的 T11 矩阵、脚本与读数入 `docs/verification/ref-calib-1226/` 跟踪；岳明确终裁 C1 路线（不再留 R-B/R-C 待选） | 已完成并退出：丙校准证据与 03 审查修正已入库（`docs/verification/ref-calib-1226/`），岳 2026-12-26 终裁 **Agent 泛化**（先能画再画对后画好；R-B 撤销只作 B 独立参照，R-C 不作默认）；校准发现的工具缺口按 §2.3 三步单批另报 |
| **Phase 1：本版「能画 → 画对 → 画好」与 Agent 泛化双绘跑通** | 以**陌生题独立成图优先**为首版目标：按 `tasks/draw-line.md` 推进通用能力拆解批次与授权后的每题独立双绘；优先打通自然语言/原理图两类陌生题由 Agent 从需求提取到受守卫工程落图、重载三关与看图自纠错的闭环，不把后期美化、C2 修图或 C3 审查后修改闭环当首版前置 | 岳点名的陌生题上 Agent 独立画出**交付三关全过**（含保存关闭从磁盘重载 Protel2 逐脚与原生视觉）的完整工程；正式题逐题独立双绘并完成首稿与失败封存、C 电气需求与 D 视觉独审、对原工程/互比；按 §3.6 给出全题分母（含失败/拒答/未验证）的首次独立成图率（排除人工代做/临题改工具）与迭代后成图率及需求覆盖/逐脚/干预/工具改动依赖/耗时/对照差距；留出盲测按源项目切分未污染（不用四题或 2–4 代表题冒充泛化）。**不以仅交指标报告/评测规程而未在陌生题画出过三关工程，或只完成后期美化/修图/审查闭环充当 Phase 1 首版达标；交付三关不降低** | 待派未开工（丙校准已收口；路线已定 Agent 泛化，G01/G02 待派未开工，其余批次未开始；能力未证已通。当前仅完成路线文档更新，未授权开发/新拓扑实测/真机；各批与双绘题目开工仍须岳点名授权） |
| **Phase 2：C2 修图与画法快照闭环** | `agent-adjusted` / `moveblock` / `PlanAttributeMove` 在 V4 授权页真机闭环白名单 + 画法快照回放对账/防冲手改/外部改动侦测；按三步批补最高频局部缺口 | 局部修改后未涉及器件/线/字位置差分为零（或有申报理由）；每条白名单能力均完成「写→保存→关闭重载→Protel2→lint→原生视觉」；负控变异全红 | 未开始（离线局部能力与拒绝边界见 §3.3，V4 真机闭环白名单未建全；真机批须逐批授权与 `bridge-real` 串行） |
| **Phase 3：C3 审查后修改与三阶段产品化** | review `Finding` → 忠实度修图 vs 设计变更分栏 → 受守卫修改与复验闭环；三阶段文件交接与验收哈希合同按需要薄封装进 CLI/DSH（走集成锁） | 代表性审查发现（含错网、缺连、隔离域、过压/选型类设计项）端到端通过；设计变更未经确认零写入；改后原 finding 消除且无未解释新增 finding；跨题扩投评测另行逐案授权（P4 `10/30/5` 门槛未达、只作未达参考，不作已授权扩投、不宣传泛化） | 未开始 |

- **续接指引**：新会话读完 §1 权威件后，查看 `tasks/draw-line.md` 的「当前缺口与下一小批」「当前待派队列」确认当前批次号、G 序号依赖与授权范围，再打开对应 `docs/verification/<批号>/PROJECT.md` 与 `design-intent.json`（行内代码路径）续作；**绝不凭旧对话摘要里的旧路线（待选 R-B/R-C、2–4 代表题、四题泛化）、命令或坐标续跑**。
