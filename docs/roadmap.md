# Roadmap（统一入口）

> **三份文件的分工，先记这一条**：
> - **本文件 = 稳定层**：产品方向、版本骨架、验收门槛。改得慢，改了要岳点头；逐批实验读数不堆在这里。
> - `tasks/SCHEDULE.md` = **滚动层**：下几个版本的具体任务、依赖、状态。
> - `tasks/TASKMAP.md` = **全图**：所有任务的索引（编号/主题/状态/证据），按编号查。
> - `docs/product-boundary.md` = **边界**：做什么、不做什么。判断「这算不算我们的活」看它。
>
> AI 开工前的最小阅读路径：本文件 §1 → §2 → 你要做的那个任务的 `tasks/<批号>*.md`。
> 不要从 `PROGRESS.md` 开头读（流水账，只用于 grep 查历史细节）。

---

## 1. 当前在哪（2026-12-23 更新：v0.6.8 正式版 Latest，v0.6.9-rc.2 预发布已发布）

- **当前正式版 `v0.6.8`**（2026-12-22 发布，非 prerelease、当前 Latest；tag `v0.6.8` → `8ed670f`，取代 `v0.6.7` 与预发布 `v0.6.8-rc.1`）：主线为供电入口到逐负载路径与保护/反向回供/工作条件审查、报告首页优先风险、原理图原生保真读取与跨页身份隔离、离线布局编辑/源页回放与绘制编译约束更新。按 L2 + 三组件（Rust/Connector/DSH）验收，18 个 L2 失败已核实为基线既有失败，未跑 L3；详见 [v0.6.8 发布说明](releases/v0.6.8.md) 与 [验证记录](releases/v0.6.8-verification.md)。
- **最新预发布 `v0.6.9-rc.2`（2026-12-23 发布，`prerelease=true`，非 Latest）**：在 `v0.6.9-rc.1` 之后集中交付审查可信度修复（多 PCB 缺分区时 `footprintScope.checked: false` 门控且 `completion.verdict` 保持 `incomplete`、重号按 `Add into BOM`/`Convert to PCB` 三档分流但保留 `net.pins` 截断、`review finalize --dry-run` 与 `parts hunt --cache-only`、`boardEndpoints` 报告附加小节与 resume 实时补算、bridge 可选分页与快照哈希），并修好徽章原理图 P2/P3 矩阵 LED 网络标签位置、固化 `.eprj3` 工程级离线生成路线进绘制 SOP、同步 `_rust` 二进制为 `0.6.9-rc.2`。L2 + 三组件一次通过（pytest 538 passed / 1 skipped），**未跑 L3、L4 未通过（8/14）**，光耦共地审查盲区与重号截断仍在，`test_200a_report_integration.py` 1 项基线红已披露；connector 仍为 `0.6.4`（含新可选参数）。详见 [v0.6.9-rc.2 发布说明](releases/v0.6.9-rc.2.md) 与 [验证记录](releases/v0.6.9-rc.2-verification.md)。
- **绘制主线当前路线（岳 2026-12-26 归位，最高依据 `AGENTS.md` §0）**：原理图绘制与局部改图主链是 `agent-adjusted`（`draw move-propose` → `edit plan --move` → `moveblock` → 授权 `edit apply` → 保存关闭从磁盘重载后 Protel2 逐脚 + `draw lint` + 原生独立视觉），新建整份多页走 `.eprj3` 离线工程生成手册；`draw compile` 仅为辅助首稿草稿链。此前「追平参考工具 `easyedatool` 自动首稿差距」的编译器/布局扩充与 `jointcompile`、`wp-*` 批次已判方向错误并回退出本地 `main`，不再作为当前主攻（早期第一枪离线增量 `127a5e4`/`70add0e`/`e8af7d5` 属当时历史记录，本地报告路径 `evidence/sch-binding-integrate-1222/REPORT.md` 不入库不作链接）。历史 [068D 轻量绘制与局部修改](../tasks/draw_lightweight_068.md) 提出的「少声明、局部稳定、文字可编辑」原则保留作局部编辑参考；岳 2026-12-26 已终裁绘制主路线为 **Agent 泛化**：当前由独立 Agent 先用现有受守卫工具（`agent-adjusted` 与 `.eprj3` 离线工程生成）和官方 `lceda-pro` 从自然语言/原理图自主成图、看原生图纠错（先能画→画对→画好，不强迫备网表，仍守交付三关与授权）；`easyedatool` 只作独立双绘中隔离运行的 B 侧对照（独立上下文与目录），**撤销 R-B 给 A 底稿和待选 R-B/R-C**（R-C 不作默认），旧四题只回归。丙校准已收口，G01/G02 待派未开工，自有白纸三关泛化能力尚未证明已通；原理图绘制优先、审查线暂不独立推进新功能批。流程与阶段门见 [draw-development-process.md](draw-development-process.md)。
- **绘制当前三关读数与未过缺口（机器闸与视觉闸分开）**：P07 声明型串联内联与上游 opt-in `enrich_auto_first_draft` 已合入并推送 `main`（离线原尺 `P01–P08` + `hiddenA` 在显式上游声明下 15/15 过尺；`P07_chain` 未声明裸输入由上游派生后内联、引擎裸跑未声明仍 abstain；`docs/verification/p07-inline-1222/REPORT.md`、`docs/verification/auto-spec-enrich-1222/REPORT.md`）。光耦与 P07 的原生三关已由 D2 补上：6 件隔离光耦（`b143ade`，显式声明编译 + 4 处地脚 `agent-adjusted` 修正）与 P07 霍尔输出支路（页 `2e2aa107ff1f4ba7`）在 `/test v4` 过机器两关与独立视觉（P07 持久性记 `saved_unverified`，按 `AGENTS.md` §0.4 关闭从磁盘重载环另核；公开证据 `docs/verification/parity-isolated-opto-1223/` 与 `docs/verification/d2-p07-native/`），均限特定显式声明样例、不外推泛化；MCU `BOOT0_N` 源网表脚冲突（D3）改接 61 脚还是改网名待设计者确认。12-23 新增工程级 `.eprj3` 离线生成路线实证：徽章三页（含两个 128 灯矩阵）在宿主过 `format validate` 0E/0W、Protel2 73/73 网络 + 31/31 NC + 294 器件回验与渲染视觉关，但该路线 SOP（`docs/draw.md`）仍不承诺任意拓扑零声明泛化。
- **跨题型泛化与 2026-12-09 十月负结果锚**：12-16 起授权的跨题型泛化各批（离线部分通过、部分批次停止未验收）当时读数已原文移入 [`docs/archive/roadmap-history-2026-10-12.md`](archive/roadmap-history-2026-10-12.md)。2026-12-09 已复核十月先例：反激整页 `0 candidates`、golden 仅 `49→47`，模板＋约束＋硬闸换皮不是新答案；可复用的是审查、证据与受控局部修复的 `reference-replay`，不宣称泛化。
- **历史 P7 原生落图边界（未验收锚）**：test V4 新 P7（`f22507d3d27273da`）离线对账通过但独立布局视觉 fail、native symbol art 未验收，不得当成自动整页能力交付（见 `docs/pits.md` 54–60 与 `evidence/doorlock-a2-engineered/native-v2/`）。
- **审查线当前方向**：068Q 的审查质量与可复现性主题已随 `v0.6.8` 交付供电路径/保护与首页优先风险等核心项（[068Q 审查质量计划](../tasks/review_quality_068.md)），`v0.6.9-rc.2` 又完成审查可信度门控、重号装配三档、`boardEndpoints` 展示与 resume 补算及重号截断保留评估（`docs/verification/dup-net-pins-assessment-1223.md`）。下一批候选 R1–R5（披露对齐/截断分桶、`triage` disposition 台账、实例级重号建模、光耦共地规则与 L4 真值、正式版与 connector 版本策略）审查 R1–R4（除 L4 独立真值待工程师签核）与绘制 D1–D4 均已本地合入（见 SCHEDULE 状态列）；下一滚动版本的正式入选批次与 R5 发布项仍**待岳选定**，按 [SCHEDULE](../tasks/SCHEDULE.md) 滚动推进，未授权不开工。`#87②` PCB `export.render` 目视与 `#87⑤` readback value/mpn 在线复测等历史开放项按各自任务书核实，不写成已完成。
- **官方 LCEDA CLI 主通道（主通道口径，2026-12-07 岳裁）**：官方 CLI 为主通道、bridge 兼容回退，写仍预览→授权→回读；`boardwise lceda status | preflight | drc | netlist | render` 已接顶层 CLI，必须在**正常标签宿主**运行（树内 Low 完整性 exe 会失败）。直接 CLI 在 `b6fbe5be75b71b39` 页 `runtimeVerified=true`、有 26 条原生 warn（退出 0 不是干净）；另一页 `d87d88fe7344edee` 在真实 DSH 下 0 项仅限该页（`evidence/lceda-cli-dsh/REAL-CALL.md`）。PCB `260f9f1388330f3c` cached 1 条、fresh + groups 0 项（`evidence/lceda-cli-dsh/PCB-ACCEPTANCE.md`）。
- **LCEDA 三项消费已验（2026-12-07）**：`boardwise_lceda_netlist`（Protel2 `38,563` B，`evidence/lceda-cli-netlist/PCB1-ACCEPTANCE.md`）、`boardwise_lceda_render`（原生 PNG `281,796` B，`evidence/lceda-cli-render/PCB1-ACCEPTANCE.md`）、`boardwise_review_official_evidence` 写入 `report.officialCli`（`officialCli` 节）并由 `boardwise_review_read` 读取、`VERDICT_FIELDS_CHANGED=[]`（`evidence/lceda-cli-review/REAL-DSH.md`）；报告仍 `incomplete`（`76` ERROR），不得写成 clean。本机历史 beta 安装属**部署适配**非发布，12-05 快照见上方归档；多 session 不自动 open/stop/切页、不暴露任意 JS。
- **V4 / V3 边界与双主线**：归档多 PCB 不等于在线容器、多板＋库或实时 PCB 位图已验证，统一口径见 [`docs/v3-v4-boundary.md`](v3-v4-boundary.md)。0.6.0 后保持绘制算法与 Rust strangler 双主线，shared、全量测试与真机串行；派单入口 `tasks/review-line.md` / `tasks/draw-line.md` / `tasks/shared-platform.md`。
- **发版节奏与分级闸**：按[分级发布规则](testing-doctrine.md#发布闸)执行，普通补丁默认 L2，重大变更与阶段集成按明确授权走 L3。环境修复只复测失败项和关联用例，公开发布仍须验收发布件。正式版一周最多一发、何时发由岳定（2026-10-17 岳裁），其余版本一律内测（prerelease）；daemon 与 connector 只要求 major.minor 系列同步、补丁号独立；DSH 插件版本与 boardwise 外部版本对齐，不为对齐自行改号。

---

## 2. 版本骨架（细节在 SCHEDULE）

> 已发布行的日期为 GitHub Release 正式发布日期（`gh release list` 核对，均非 prerelease）；tag 提交日期与 Release 发布日期可能相差数日，逐版哈希与验收报告以 Releases 页面及 `docs/releases/` 为准。

| 版本 | 主题 | 门槛 / 发布状态 |
|---|---|---|
| **v0.5.14–v0.5.22 区间** | 190S 定标、515/516 审查与保密闸、520–522 资料获取三连、527/527D 收口 | 已发；逐版内测/正式属性与 notes 见 GitHub Releases 与 `tasks/SCHEDULE.md` |
| **v0.6.0–v0.6.3**（正式版） | `v0.6.0`：122E / 540 平台准备 / 542 人工锚；`v0.6.1`：V4 多 PCB 与 041 / CH343 关闭重开；`v0.6.2`：离线铜路径、真实网络类、声明式服务支路；`v0.6.3`：在线多跳铜路径、多单元身份、保存候选与局部调整守卫 | 均已正式发布（tags `v0.6.0`…`v0.6.3`）；各自发布快照读数见 Release notes，不据此承诺任意拓扑自动画好 |
| **v0.6.4**（正式版，2026-11-28 发布，tag `6d2e88e`） | Rust 审查计算内核随附发布件并默认启用（优先 Rust，不支持时回退 Python） | 已正式发布（`prerelease=false`）；发布说明 `boardwise v0.6.4` |
| **v0.6.5**（正式版，2026-11-30 发布，tag `0364dbe`） | V4 为唯一在线宿主目标（legacy `.epro2`/`.eprj2` 离线读取保留）、`draw preflight` 图幅证据链、离线 `draw move-propose` 链、跨模块铜须合岛/显式处理、官方 LCEDA CLI 封闭只读适配起步 | 已正式发布（`prerelease=false`）；离线 move 首版仅普通器件 v1 平移，旋转/附件/CBB 等仍具名拒绝 |
| **v0.6.6**（正式版，2026-12-08 发布，tag `5bfeddb`） | 多 group archipelago 合页与 part-first 阅读链、内部封闭 `lcedaapply` 写传输与六缝审计加固（不新增公开 `draw apply` verb）、DER-114 A2 原生示例 | 已正式发布（`prerelease=false`）；多组能力限合成场景，示例为 agent-assisted 非通用一键生成 |
| **v0.6.7**（正式版，2026-12-14 发布，tag `5c572a4`） | 接入立创官方 CLI、大工程审查进度跟踪与断点恢复、加强原理图布线校验、支持 DeepSeek Harness 0.3 | 已正式发布（`prerelease=false`）；Connector 0.6.4 用户无需重装 |
| **v0.6.8**（正式版，2026-12-22 发布，tag `8ed670f`） | 供电路径/保护/反向回供与工作条件审查、首页优先风险、原生保真读取与跨页身份隔离、离线布局编辑/回放与绘制编译约束 | 已正式发布（`prerelease=false`，当前 Latest）；L2 + 三组件验收，18 个 L2 失败核实为基线既有，未跑 L3；详见 [发布说明](releases/v0.6.8.md) |
| **v0.6.9-rc.1**（预发布，2026-12-23 发布，tag 指向 `9f2c3ca`） | 首轮 0.6.9 预发布：供电/桥接/绘制增量与隔离光耦链路初验 | 已发布（`prerelease=true`，非 Latest）；详见 [发布说明](releases/v0.6.9-rc.1.md) |
| **v0.6.9-rc.2**（预发布，2026-12-23 发布，tag 指向 `dce1257`） | 审查可信度门控与重号三档、dry-run/cache-only、bridge 可选分页/hash、`boardEndpoints` 报告与 resume 补算、`_rust` 同步、`.eprj3` SOP 与徽章 LED 标签修正 | 已发布（`prerelease=true`，非 Latest）；L2 + 三组件一次过，未跑 L3、L4 未通过（8/14），光耦共地盲区与重号截断未修；详见 [发布说明](releases/v0.6.9-rc.2.md) 与 [验证记录](releases/v0.6.9-rc.2-verification.md) |
| **下一正式滚动版本（版本号与正式/内测属性待岳定）** | 按 `AGENTS.md` §0 与 [draw-development-process.md](draw-development-process.md) 推进 **Agent 泛化** 主链能力（参考 [068D](../tasks/draw_lightweight_068.md) 局部稳定经验，当前由独立 Agent 先用 `agent-adjusted` 与 `.eprj3` 现有受守卫工具自主成图，`easyedatool` 只作隔离 B 侧对照，R-B 给 A 底稿与 R-B/C 待选已撤销，旧四题只回归；丙已收口，G01/G02 待派未开工、能力未证已通）；绘制 D1–D4 已本地合入；审查 R1–R4（除 L4 真值）已本地合入；审查 R5 正式版与包版本策略待岳拍板 | 状态见 [`tasks/SCHEDULE.md`](../tasks/SCHEDULE.md)、[`tasks/draw-line.md`](../tasks/draw-line.md) 与 [`tasks/review-line.md`](../tasks/review-line.md)；**未授权不开工**；L3/L4 与真机须单独授权 |
| **v0.6.x** | 041 跨板网络（DRAFT → 细化）+ **V4 适配** + **Rust strangler**：新工具/引擎默认 Rust，例外登记；旧工具垂直迁移 | 合同对齐 → Rust 默认 → 临时 Python fallback → 删除旧实现；迁移与算法不同批 |
| **0.6.0 后（独立方向）** | **AI 电路语义编译层**：网表 → 类型化、类 C 的可读语言；AI 读编译后的电路语义 | 563A/B 首批完成聚焦验收（统一读取、实例查询、原始事实回验与 two_pin/parallel/series 投影）；合同见 [`docs/circuit-semantics.md`](circuit-semantics.md)，真实 V3/V4 与真机未据此新验 |
| **v0.7.0** | Rust 接管全部受支持主流程；connector/DSH 薄适配可留 TS | 验收主流程，不追求逐行翻译全部 Python；无长期双业务实现 |
| 远景 | R5 SPICE：等**绘制过关** + **041 跨板网络**两个前置 | 前置未满足不动 |

---

## 3. 五个方向（R1-R5，指针 + 一句话）

| 方向 | 一句话 | 状态 | 详情 |
|---|---|---|---|
| **R1** 桥能力补齐 | connector 四个实测缺口（小件） | 已随 v0.5.12 落 | `tasks/roadmap/R1-bridge-completion.md` |
| **R2** PCB 审查加深 | 禁布区消费/镀铜孔/重构债/丝印闭环 | 已随 v0.5.13 落 | `tasks/roadmap/R2-pcb-review-deepening.md` |
| **R3** KiCad 第二宿主 | 第二宿主接入，先侦察后最小闭环；战略：立创和 KiCad 的 harness 都在野蛮生长期，先到吃赛道 | 侦察未开工（0.6.0 后） | `tasks/roadmap/R3-kicad-harness.md` |
| **R4** 真热更 | stub + 动态载荷，消灭「更新要重载编辑器」；实验④已过（菜单点击免重载激活） | 阶段二待立（岳裁：stub 立不立项） | `tasks/roadmap/R4-true-hot-update.md` + `outputs/R4/` |
| **R5** SPICE 侦察 | 只回答「路在哪、通不通」，不写功能 | 冻结（岳 10-17 裁） | `tasks/roadmap/R5-simulation-recon.md` |

---

## 4. 原理图绘制质量主线（当前主攻：验收锚、历史裁决与防夸大边界）

已知病灶（岳 10-15/16 反馈）：线缠在一起、线穿过器件、GND 标识重复、电阻/GND 无意义翻转 180°、走线绕弯。
当前验收口径：「一眼认出反激」人工锚已在 542 由岳确认达成（见 `tasks/542_schematic_3_0_nov01.md`），但这**不等于任意电路都能自动画好**；目标是在声明支持的电路族内自动产出工程师首次可接受的图，超出能力边界给可复现拒因或明确转入 `agent-adjusted`。绘制质量裁决细则见 `boardwise-draw` skill 与下文 **4B** 内部审图门；agent 与解释器的分工见下表 543 行（分工方向不得倒置）。

| 批 | 内容 | 状态 |
|---|---|---|
| 201A | 旗标策略「一地一符号」+ 预览旗 136→92 | 已落 |
| 201B | 布局退火重写（33 关系全满足；拓扑搜索兜底） | 已落 |
| 201C | 布线协商（rip-up & reroute、软预留、escape） | **不复活（543H）**：旧实验因 150 落地页回归踢出 v0.5.15；当前基线未复现目标缺陷，旧 patch 对当前代码不可应用。交叉计数是独立后续账，不借它复活旧方案 |
| 201D | 落位搜索加文本行代价 | **部分落，旧方案不复活（543H）**：`pin-text` 随 525 落，`text_overlap` 由 526 撤回。当前 island 路径已在布局前计文字行租金；same-statement 指标披露独立跟进，见 `tasks/201d_text_row_cost.md` |
| 201E | A* 布线效率 | 已落；实测与边界见 `outputs/201e/evidence.md` |
| 542 | 反激整页编译、落图、逐脚连通、live/replay lint、宿主视觉和关闭重开持久化 | **P0 完成，岳已确认人工锚**；证据 `evidence/542/final-p4.md`、`evidence/201h/live/` |
| 543 | 拓扑角色驱动的构造式布局：**agent 声明功能岛、核心与阅读关系，解释器负责确定性几何**；CH343/CH340 两个拓扑 | **两拓扑三关通过**，随 `44901da` 提交；CH343 P38 `saved_verified`，CH340 P39 `saved_unverified`（待关闭重开）；证据 `evidence/543g/`、`evidence/543n/`、`evidence/543h/` |
| 700AN | **跨岛零铜**：废止页级 `flow.mainPath` 整线例外；编译前声明拒 + after-proof 实际跨模块导体拒 | 规则已落；但同批单岛 RC 机器绿候选曾独立视觉判废（**RC 未过视觉**），转 700AO；不宣称 RC 已可交付，证据 `evidence/700an/REPORT.md` |
| 700AO | **单模块内部网误发 port 标签**：RC 候选 FILT 断头标签与 C1 引脚出线问题 | RC 单岛问题从 700AN 转 700AO 跟踪；当前状态与排期以 `tasks/700ao_rc_internal_port_labels.md` 与 `tasks/TASKMAP.md` 为准，未过视觉不写成通过 |

548 系列支路/文字座椅/串联预留与局部座位的逐批实验长记录（2026-11-07 至 11-11），以及 12-05/11-30 的旧现状摘要，属于时点实验与历史快照，已**原文**移入 [`docs/archive/roadmap-history-2026-10-12.md`](archive/roadmap-history-2026-10-12.md)，当前进展看 §1 与 `tasks/draw-line.md`。

### 4A. 早期 201x 诊断基线（历史读数，非当前读数）

上方 201x 与早期模块级读数保留为诊断历史，不再写成「人工锚尚未通过」的当前状态。

| 靶子 | 现状 | 目标 |
|---|---|---|
| 模块居中于图框 | `occupied_ratio=2.7%`，挤在左上 | 模块整体居中，留白对称 |
| 交叉 | `crossings=12`（明细见候选 `evidence.softReasons`） | ≤4，理想 0 |
| 文本行间隙 | `min_text_gap=0`（`C11` 的值被裁） | 行间有间隙、无裁字 |
| 器件栅格对齐 | `unaligned_part_pairs=156` | 大幅下降（同列/同排成组） |
| 信号流向 | `HV` 左、`SEC_12V` 右、`GATE`/采样下（已可读） | 保持 |

这些是 201x 时的诊断基线，不是 P38/P39 的当前读数；交叉与 same-statement 文字指标仍是独立后续项。
真机只使用任务书逐字授权的测试工程与空页；**Board2/P1 是用户参考页，不是试验场**。

### 4B. 绘制完成的验收流程（岳 2026-10-18 定：画完必须过内部审图门）

**规则**：`draw compile` 出了候选、渲染出 SVG 之后，**必须再派一个独立子代理做「看图画审」**。
审查子代理的产物是**给工程师看的人话意见**，不是指标清单；审查结论直接汇报给用户，
不允许把「几项指标达标」当作「画好了」。

**为什么必须是独立子代理**：画的人和看的必须是两个上下文。同一个上下文里刚调完布局的模型
会替自己的结果辩护——它会念 `crossings=4`、`overlap=0`，而工程师第一眼看到的是「这一团挤在
左上角」。它也不会承认「这个反激看起来像个 Buck」。

**审查子代理的输入**（只读，不写代码）：
- 渲染出的 SVG（必须真的看，不是只读 metrics）
- 布局数据：器件坐标、关系判定、`occupied_ratio`、`crossings`、`min_text_gap`
- 人类参考图（如反激辅助电源 P1：32 器件 / crossings=0 / occupancy=35.4% / bbox 1044×326）
- `docs/roadmap.md` §8 的三条可读性裁定

**审查清单（逐条给「像/不像 + 理由」，不许只给分）**：

1. **一眼能叫出名字吗**：这是 Buck / 反激 / LLC / RC 滤波？第一眼看着像什么？（对照岳的判据：
   RC 必须读成 R+C 不能读成 CR）
2. **高低压能分辨吗**：隔离带两侧是不是成块，有没有穿插？
3. **核心在主环吗**：拓扑核心件是否构成连通块；被外置的件是否只有滤波电容/小外围这类可外置件，
   且都用 label 接回。
4. **难看的地方**：器件挤成团、长直连线、线穿过器件/文字、文字压焊盘、器件朝向不一致、
   留白不均衡。要指出**具体哪个器件**，不许写「整体尚可」。
5. **和人类参考图的差距**：差在哪一维（密度 / 交叉 / 对齐 / 流向），差多少。

**审查是内部循环，不向用户提交报告**（岳 2026-10-18 补正）：图是模型画的、审的也是 AI，
所以这一环是**内部质量门**——画完 → 审 → 不过就改 → 过审才把图交给用户。给用户的只有
**图本身**（外加一句必要说明），不是审查意见。审查报告不进交付物。

**审查结论的写法**：用「工程师会怎么喷」的语气，先给结论（能用 / 勉强 / 不能看），
再点名具体器件。这份意见是**内部返工依据**，不是给用户读的文档。

**最终通过权在用户**：过审只代表「敢拿给用户看」；用户看了点头才算通过。

### 4C. 2026-12-19 拍板的多代理三阶段协作与「画出来 / 画对」

2026-12-19（周六）下午岳就原理图绘制的多代理协作与后续阶段拍板的方向（原话、合同全文与落地读数整理在 [`docs/draw-staged-collaboration-contract.md`](draw-staged-collaboration-contract.md)，由本节做稳定层索引）：

- **协作方式**：一个主代理统筹整个原理图绘制与审核流程；不按功能模块拆成多个并行绘图代理（粒度太细会接口与风格不对齐），而是按**三阶段串行**换上下文执行——**01 规划与语义冻结 → 02 整图绘制 → 03 独立审查**。针对大模型 400K+ 上下文漂移与遗忘，靠**共享项目文档与验收摘要文件交接**，不靠跨阶段对话记忆。
- **防虚报验收**：执行者只能交 `submission.json` / `REPORT.md` 并声明 `submitted`；独立检查器读原件写 `acceptance.json`，主代理独立复验后写 `ACCEPTANCE.md`，**执行者报告与独立验收分离，不可自签或凭文字覆盖失败**。主代理审「摘要 + 固定风险抽查」，矛盾或缺证据时才扩读或串行派诊断代理，避免主代理逐脚深挖把上下文耗爆。退回规则：源/意图变从 01 重来，图纸变从 02 重来，审查证据不足在 03 补证，不在原记录上改绿。
- **审查线定位**：审查线从立项起服务于原理图与 PCB 绘制；在绘制流程中嵌入 **01 冻结前、02 提交整图时、03 交图前** 三个时机，复用同一条审查线按阶段配检查项，不另起第二套“轻量审查系统”，也不把 `LayoutPlan` 内部对象塞给审查线。
- **版本职责方向**：「能完整画出来」（输入交接、可解析产物、基本可读、交接证据完整）与「画对原理图」（源与图纸双向一致、漏/多件、换脚、误合网、隔离域、NC、标签作用域与覆盖缺口核对）**分阶段推进**，且「忠实画出源设计」与「源电路本身是否合理」分栏记录。当时口述拟分别归 0.6.8 / 0.6.9；**现行对齐**：`v0.6.8` 已于 2026-12-22 发布为综合正式版，下一滚动版本号与批次绑定仍以岳裁定和 `SCHEDULE.md` 为准。
- **P1–P5 研发能力阶段**（研发里程碑，与单图 01/02/03 执行阶段正交）：P1 原生身份/旗标/图纸事实 → P2 可审计的局部编辑 → P3 把失败原因变成求解约束（旗线共占位与可中断预算）→ P4 验证 AI 到底在哪一步有增益（成对阅读与 A/B/C/D 等预算对照）→ P5 独立复核与交付边界。P4 的「10 个全新项目 / 30 模块 / 5 整板留出」扩投门槛**尚未达成**。
- **当前落地状态**：三阶段合同与模板已在本地 `evidence/draw-contract-7e99/` 用 P3 r3 证据完成离线回放验证（01/02 `accepted`、03 因历史视觉失败 `rejected` 退回 02，策略与文件变异均按预期拦截），**但尚未接入生产 CLI / DSH 工具 / 宿主自动调度**；P4 离线成对阅读与 H14/H15 多组对照未证明默认塞关系或加模型重试有净增益。后续整页首稿主线按 §1 的 **Agent 泛化** 终裁路线推进（独立 Agent 先用现有受守卫工具自主成图，`easyedatool` 只作隔离 B 对照，068D 保留局部编辑原则而非首稿扩充方向；旧四题只回归，P4 扩投门槛未达且未授权，G01/G02 待派未开工）；将三阶段合同正式产品化须另立任务书走集成锁与岳授权。

---

## 5. 不进这条路线的（明确不做）

见 `docs/product-boundary.md` §2。最常被问的四条：通用工艺 DRC 重造、通道层硬拼、
全自由绘制、PCB 自动布局布线——都不做。

---

## 6. 历史路线的处置

- `docs/roadmap-2026-09-18.md`：**已归档**（9-18 的基线判断，部分已被后续批次落地超越；保留作为「当时为什么这么判」的证据，不再作为现行路线）。
- 上游对照快照：`../work/upstream-2026-09-18/`（如有），以及 `outputs/product_audit_2026-10/`（已固化进 `docs/product-boundary.md`）。
- 2026-12-22 文档瘦身归档：原 `docs/handoff.md` 2026-11-30～12-16 旧状态段与 715–717 逐批流水移入 [`docs/archive/handoff-history-2026-12.md`](archive/handoff-history-2026-12.md)；原 `docs/roadmap.md` 旧 §1 历史读数、旧版本骨架表、§4 长实验流水及 §7/§9/§10 旧版长叙述原文移入 [`docs/archive/roadmap-history-2026-10-12.md`](archive/roadmap-history-2026-10-12.md)。两份均为 git 跟踪归档，供历史追溯与历史测试钉校验。

---

## 7. 审查线的资料获取分层（R6，2026-10-18 立项）

**问题**：审查报告会列「需要补数据手册」的器件，真正需要手册的是 IC / 模块 / 隔离器件（阻容电感参数多在归档目录字段里）。按成本从低到高分层：

| 层 | 做法 | 状态 / 边界 |
|---|---|---|
| **L0 榨干归档** | `Type` / `LCSC Part Name` / `Supplier Footprint` / 板上 `value` / `mpn_value_code()` 交叉，≥2 路一致确认，冲突记 WARN | 已落（`c51e3e8`），零外部调用 |
| **L1 结构化料号库** | 立创/华秋 part 参数接口，返回字段而非 PDF | 规划 |
| **L2a 地址直取** | 合法 C 号 → 立创 detail API → `pdfUrl` → 下载 → 提取（`parts hunt`） | 下载通道已落（520）；**瓶颈在提取面**（`datasheet.py` 供给名白名单不足，`VDDA`/`VCCI` 等读不出 facts，扩提取面归后续任务） |
| **L2b 搜索兜底** | 只有 MPN 的料：工具出工单，harness 子代理检索，URL 回灌同一条下载/提取路径 | 工具侧已落（`--apply`），harness 侧接线按任务书 |
| **L2c 提取面扩科** | 供给名白名单、中文手册、非 TI 排版 | 规划（521） |
| **L3 问用户** | 只问 L2 也没搜到的，附「查过哪些来源、缺哪个字段」 | 现有 |

**L2 子代理纪律（岳 2026-10-18 定）**：并发子代理最多 5（硬上限 10），每子代理 3–5 颗料；PDF 与网页原文不进主代理，只回固定 schema JSON（MPN/字段/缺项/URL/日期/状态）；单颗失败隔离（`ok`/`not_found`/`ambiguous`/`parse_failed`）不拖垮整批；一颗料只取一份权威 PDF，同 MPN 冲突不覆盖已有 `verified`；跨板进货架缓存命中。

**三档可信度（522 已落）**：`facts_trust` 取 `candidate` / `machine_verified` / `verified`（039 旧布尔 `facts_verified` 保留为只读兼容 property）。

| 档 | 谁来授予 | 能驱动什么 |
|---|---|---|
| `candidate` | `parts fetch` 正则提取、`parts add` 初稿 | 什么都不能驱动（039 现状，未松） |
| `machine_verified` | `parts hunt --apply-facts` 过 521 四道 gate（schema、页码范围、引文逐字、pin 印在所引证据块内；另有 `no-document`/`duplicate-claim` 两个前置拒绝，详见 `docs/parts.md`「The gate」） | 载流/降额/间距/dropout/区间的计算；**不驱动连接结论、安规、隔离** |
| `verified` | 人工 | 全部 |

**判据（结论 vs 数字）与报告不涂绿**：`FactsRule.REQUIRES_HUMAN_VERIFIED` 默认 **True**（`conn-nc-and-must-connect` / `pwr-supply-on-known-domain` / `arch-nrst-closure` / `arch-opendrain-pullup` / `arch-sense-bias-closure` 等判连接/安规的保持 True，逐条清单见 `docs/parts.md`「The gate」）；`machine_verified` 驱动的 finding 由 `core.parts.machine_trust_note` 统一加「参数来源：机器核验…未人工确认」标记，`completion.factsTrust` 分三数，进 `unreviewedByClass` 桶，不把 verdict 推向 `complete`。

**保密**：L2 查询只含单个 MPN，不带网名、位号、工程名或电路功能；企业项目可按 `docs/product-boundary.md` 硬边界整体关闭 L2。

---

## 8. 岳 2026-10-18 的三条可读性裁定（绘制线，比「关系全过」高一层）

现有编译器只保证**局部关系**（`same-column` / `below` / `right-of` / `near`…）。
下面三条是**区域级**要求，目前没有任何一等表达——这解释了为什么「33 条关系全过、无硬违规」
的布局仍然会被工程师说「不像」：

1. **高低压分区，一眼能看出隔离带**。高压区与低压区的位置要显式声明并保持成块，
   不允许两侧的件互相穿插。
2. **拓扑核心必须在主环路里；塞不下的可以拎出去，但模块整体仍要像一个完整拓扑**。
   岳的原话：「你可以把塞不下的部分（比如 RCD 等）拆出去，但整个模块一定要像一个完整的拓扑。
   拓扑的核心部分必须保留在这个主环路里，像滤波电容以及一些简单的小外围，才可以拆出来
   放在不远处的空白位置。」
   —— 即**两级结构**：核心（core，主环路）+ 外置（drawn-elsewhere，用网络标签接回）。
   他的板子里 RCD 吸收电路就是典型的外置件。
3. **一眼认出画的是什么**。RC 必须读成 R+C 而不是 CR；Buck 一眼是 Buck，反激/LLC 一眼能认。
   顺序与相对位置要对上人脑里的拓扑图，不只是「几何合法」。

**对一句话判据的要求**（以后每批绘制改动都要过）：

| 判据 | 怎么量 |
| --- | --- |
| 隔离带两侧不穿插 | 高压区与低压区的件包围盒在隔离轴上的投影不交叠 |
| 核心拓扑连通 | 核心件集合在「网连通 + 几何邻近」下是一个连通块 |
| 外置件不越界 | 外置件不得进入主环路的包围盒内部，且必须有 label 接回 |
| 顺序可读 | 两脚件的引脚顺序（如 R 在 C 之前）与信号流向一致 |

**当前缺的东西**：`presentation.modules` 只有一个 `flyback_core`（19 件全在里面），
没有 core / drawn-elsewhere 两级；也没有「高压区 / 低压区」的声明。113 的五模块拆分被撤回，
是因为每个片段单独都不是「完整反激」——这两件事不矛盾：**需要的是「一个模块 + 两种区域」，
不是五个模块**。

---

## 9. 平台迁移与「hardware harness」（排期 2027-03；岳 2026-10-18 定）

**排期**：岳 2026-10-18 明确 harness 相关安排排到 **2027 年 3 月**，当前阶段任务是把工具做好；本节只作方向记录，不占当前算法排期。日常工作与插件面已在使用 dsh（工作区 `.agents/skills` 与 `AGENTS.md` 已就位），以下深度 harness 化的早期理解仍标注待岳确认（迁移方案 Q1–Q14 未决项见 `docs/handoff.md`）。

### 9.1 真耦合与假耦合（迁移范围不要估错）

| 层 | 现状 | 迁移代价 |
| --- | --- | --- |
| **CLI / exe / bridge / 规则引擎** | harness-agnostic（离线优先 bridge、CLI/JSON 合同） | 小：底座不随宿主重写 |
| **skill 安装** | `install-skill --harness dsh` 已支持写工作区 `.agents/skills/boardwise/`（SKILL + `references/`），不再只是打印 advisory | 小：同步纪律由 `test_doc_claims` 等测试盯着 |
| **子代理派发 / 会话与持久状态** | 由会话宿主提供；项目已有任务书/证据目录/测试闸纪律 | 中：需按宿主模型对齐验收与状态结构 |
| **产品形态** | 当前以 CLI + skill + DSH 插件为主 | 大：「本身就是 harness」需单独立项与可验收定义 |

### 9.2 「hardware harness」与「CLI + skill」的区别（早期理解，待岳确认）

- CLI + skill 由模型决定调哪个命令；harness 由宿主负责工具编排、上下文与子代理管理、中间状态持久化。
- 对硬件而言护城河在编排与状态：设计归档读取与缓存、审查批处理与并发、手册检索缓存、绘制迭代与门禁、跨工程料号沉淀——不是再做一个「AI 画图工具」。

### 9.3 建议顺序与 9.4 风险（合并要点）

1. 不中断当前绘制/审查主线，算法改动与宿主迁移不同批；先跑通「离线归档 → 规则 → 报告」与 `boardwise checkup` 对拍，再谈把编排知识搬进宿主结构。
2. **风险防线**：既有测试与规则集是底座资产，迁移不能丢对拍；立项前须把「harness 比 CLI 多出来的东西」写成可验收判据，并符合 `docs/product-boundary.md` 硬边界。早期完整叙述原文见 [历史归档](archive/roadmap-history-2026-10-12.md)。

---

## 10. 540 后的双主线与集成锁（2026-10-25）

### A. 绘制算法线

多岛、布局/布线、文字/旗标与真实设计继续按 `tasks/draw-line.md` 独立派单。每批仍过机器闸、逐脚连通、视觉自审三关；0.6.0 的「一眼认出反激」最终由岳判，不用平台迁移或 DSH 工具数量替代。

### B. Rust strangler

顺序固定为 **纯函数/几何 → parser/model → review → draw → daemon 最后**。0.6.x 新工具/引擎默认 Rust，例外必须登记；旧工具按「合同对齐 → Rust 默认 → 临时 Python fallback → 删除旧实现」做垂直切片。进程边界优先 Rust CLI + structured JSON，不引入 PyO3/WASM/Node native addon；Python fallback 只过渡，不形成长期双业务实现。0.7.0 验收受支持主流程，connector/DSH 薄适配可留 TS。

### 共享平台

review 与 draw 可独立派小批，shared parser/model/bridge/core/CLI 变化一律进 `tasks/shared-platform.md` 的集成锁。**迁移与算法变化不得同批；shared、全量测试与真机串行**。任何发布、真实工程写、git 写或 worktree 操作仍需岳逐次批准。

### C. 本机 DSH beta 与官方 LCEDA CLI

官方 LCEDA CLI 主通道的现行口径与已验证据统一见 **§1**，不在这里抄第二份读数；`getNetlistFile`（[任务书](../tasks/lceda_cli_netlist_file.md)）与多页 ZIP 选图（[任务书](../tasks/lceda_cli_render_zip.md)）按各自任务书边界推进，Low 完整性宿主启动的 exe 必须失败、验收用正常标签位置或 Medium 会话。2026-12-05 本机 beta 部署适配快照与 12-07/12-12 原始详记已原文移入 [`docs/archive/roadmap-history-2026-10-12.md`](archive/roadmap-history-2026-10-12.md)。
