# 绘制线派单入口（540B8）

> **开工前**：绘制线任务**开工前必须加载** `boardwise-draw` skill
> （[`.agents/skills/boardwise-draw/SKILL.md`](../.agents/skills/boardwise-draw/SKILL.md)，与 `.kimi-code/` 副本逐字节相同）；
> 通用 SOP、真机纪律 R1–R3 与交付三关仍以 [`boardwise` skill](../.agents/skills/boardwise/SKILL.md) 为唯一权威。

**先分清任务。** 以下历史批次记录了当时的修法，不是每张新图的开发清单。

- **绘图能力建设（默认）**：按[绘制入门](../docs/draw-agent-quickstart.md)用现有工具画图。派单写明电路功能、要读通的主链和验收时要看的图面关系。交付看成图、逐脚连通和独立读图，不以补丁数或测试通过数代替。
- **绘图引擎开发（另立任务）**：按[绘制专项 SOP](../.agents/skills/boardwise-draw/SKILL.md) §6 排除意图遗漏和工具误用后，附上现有接口无法表达的关系或可复现的执行错误，再进入下文工程实现流程。

## 当前整合与自动首稿进度（2026-12-23）

- **代码基线与工程路线**：正式版 `v0.6.8` 仍为 Latest，预发布 `v0.6.9-rc.2` 已于 12-23 发布（tag `dce1257`），`main` 与 `origin/main` 同步。新建多页原理图默认走 `.eprj3` 离线生成路线（`docs/draw.md` 的 Project-file generation route 小节 + 双份 `boardwise` / `boardwise-draw` SKILL 已固化）；单页/局部受控修改与改图按 `AGENTS.md` §0 走 `agent-adjusted` 主链（受守卫 `draw preflight` 编译链只作辅助草稿/受控单页编译）。
- **徽章实证**：「提示符徽章」三页原理图（本地工程 `E:\LC Project\提示符徽章`，不入 git；按岳裁只做原理图、不做 PCB）经 `.eprj3` 路线产出；P2/P3 共 256 个 LED 阴极 `LCOM`/`RCOM` 标签已贴各自短桩端点上方、32 个母线 `LROW`/`RROW` 标签对齐母线顶端。三关：官方 `format validate` 0E/0W、Protel2 73/73 网络精确相等 + 31/31 NC + 294 器件、渲染视觉与像素审计通过；README 展示图已更新。
- **当前编译链真实读数**：P07 声明型内联与上游 opt-in `enrich_auto_first_draft` 已在 `main`（离线原尺 `P01–P08` + `hiddenA` 显式声明 15/15 过尺；`P07_chain` 裸输入引擎仍 abstain）；光耦与 P07 原生整页三关均已在 `/test v4` 完成：① 6 件隔离光耦见 `b143ade` 与 `docs/verification/parity-isolated-opto-1223/`（上游显式声明后编译 + 4 处地脚 `agent-adjusted` 修正、14/14 脚 Protel2 与导出分区一致、lint `0/0/0`、3 项错网变异先红后恢复绿、独立视觉 PASS）；② P07 输出负载支路见 `docs/verification/d2-p07-native/REPORT.md`（真实 `A3144`/`C18221460` 与 `R0603` 实测校准 profile，上游显式 `mainPaths` 声明后 `automatic` 编译、零画布手调，落图页 `2e2aa107ff1f4ba7` 7/7 脚 Protel2 与导出模型复核全过、4 次错网负控先红后恢复绿、lint 页级 `0E/0W/1I skipped=[]`、独立盲测 critic 视觉 PASS 与主代理亲看 PASS）。过程中修复了 `_rail_flag_seat` 水平出脚地/电源旗脚尖急折 S-22 通用引擎缺口（merge `55df44a`、L2 `release-374a5ed28e` 过）；MCU 脚映射经 D3 裁定 `BOOT0_N` 接 `U1.12(PA0)` 属源网表脚功能冲突（`docs/verification/d3-mcu-pinmap/REPORT.md`），改接 61 还是改网名仍待设计者确认。
- **候选与 WIP 状态（本地 `main`，未 push）**：D1 受控模块 `src/boardwise/engines/eprj3gen.py` 及其 CLI 组 `boardwise draw eprj3`（`audit-page`/`sync-flags`/`grid-audit`/`snap-grid` 四个离线子命令，`contracts/cli/v1.json` 已同步，merge `46e43ae`，L2 `release-e5667e9951` 通过；`ensure_flag_library_blocks` 与 `plan_label_placement` 尚未接 CLI，D1 未跑官方 `format validate` 与整工程原生三关）、D3 只读侦察证据、D4 `boardwise_draw_workflow` 与 `tools.guard` 前置闸均已合入本地 `main`（未 push）；`wip/dsh-draw-workflow-unfinished` 与 `wip/drawapply-carrier-legs-untested` 两个分支仍未合入、保留未删。D2 光耦与 P07 原生三关已通过（口径与边界见上条）；`_rail_flag_seat` 修复顺带消除了本地 548P126 P43 回放旧几何中 5 处 S-22 脚尖急折的 3 处，本地 `PROVENANCE.md` 已按合同记 `not-replayable`（`test_620a` 2/2 过、`test_618` 3 条历史几何/状态钉红，未改旧测试期望，待岳裁定）；700AO/P7 未验收锚与「新自动整页须逐案批准」边界不变，本结果不承诺跨题型整页泛化。

## 0.6.8 轻量绘制（2026-12-14）

[068D](draw_lightweight_068.md) 为历史轻量绘制任务书，其自动首稿扩充方向已停止，不再作为当前默认派单依据。以 712I 四岛版的补偿实线和副边横排为对照；712J 两种合岛均有 16 项硬错误，不再反复改岛名、顺序或阈值试图过关。先验普通电路的默认画法和局部修改，再验 19 件反激图。

## 跨题型泛化（2026-12-16，岳明确授权）

新增 713A 跨题型基线（`evidence/713a_draw/REPORT.md`）、713B 停止交接（`evidence/713b_draw/REPORT.md`）、713D 有效对照（`evidence/713d_draw/REPORT.md`）、713E 旗墙归属（`evidence/713e_draw/REPORT.md`）、713F 候选停止（`evidence/713f_draw/CANDIDATE-REPORT.md`） 与 [713G 联合座位](713g_parallel_joint_seat.md)。以 LDO、MCU、共地/隔离光耦和反激的匿名化、并联扰动及后续留出拓扑验证通用性；MCU 当前四组合候选族已停止。714A/B 已完成隔离光耦离线分组、独立地旗和 37 项回归。该轮历史下一步原定为转 LDO 新型号或反激分区（现已停止自动泛化扩充，未获岳点名不重启、不扩大已停止的 MCU 距离扫描）。竞品行为逆向只提供可证伪关系，不复制第二套引擎；每批仍只含一个缺口，机器、逐脚和视觉分别验收。

## 当前落点（2026-12-09，P7 未验收）

- test V4 新 P7（`f22507d3d27273da`）已有 95 件 A2 原生页。离线逐脚 68/68、NC 21/21、shorts 0，生产 readability `hard=[]`，保存后按 Unique ID 过滤的原生 Protel2 对账 274 脚/68 网一致并有错网负控；这些只证明机器条件。
- 独立原生 PNG 复核判布局视觉 **fail**：U101 压字、C101/C113 串联错觉、竖排网名、JP/VR/连接器压脚与 S-22 出线仍在。原生 DRC 303 个 warning 组、native symbol art 未验收。**P7 只留作失败证据，不是交付。**
- 下一小批不得重复“机器全绿就扩页”：先修原生文字、旗标与出线，逐项消除 `evidence/doorlock-a2-engineered/native-v2/independent-visual.md` 的拒因。`plan.target.pageUuid` 不作页身份；自动改名、离脚标签自动 stub、点表、工程级网表和断点续画按 `docs/pits.md` 54–60 与 `boardwise-draw` §5C 执行。

- **十月反证先于任何新派单**：111–121 的 lint/反激语法与求解器、134/136/137 的标签与布线代价、163/168 的闸门、173/175/178/180 的地族已做过；整页 `0 candidates`、golden 49→47、地旗同形均有原始记录。不得把模板＋约束＋硬闸当具备泛化能力的新方案复活。后续通用工作限于审查、证据、受控局部修复和 reference-replay；新的自动整页任务必须逐案批准，先交新证据再排期。

## 1. 业务边界

| 可以派给 draw 线 | 不应夹带 |
|---|---|
| PresentationSpec、LayoutPlan/PageLayoutPlan、岛/archipelago、候选/verify | review 的 Finding、severity、triage/finalize 或报告结论 |
| 布局/布线、文字/旗标、pageframe/textmetrics、draw apply/lint | shared parser/model/bridge 的顺手重写 |
| edit 引擎与画布写侧（edit 不另设第三业务线） | 复制 rules.facts / rules.decap 的电气判断 |
| `commands/draw.py` 的 draw/edit/layout-lint/pintable/validate 注册分派 | review/shared 命令或 apply 的新 DSH 暴露 |
| DSH 离线 `boardwise_draw_compile` / `boardwise_draw_lint` | live page、daemon、apply 或 TS 侧业务判断 |

依赖方向只能是 **draw → shared / draw**。地网域/自动网名、NC/引脚连通、去耦库存与CapDecision 只从 shared 公共合同读取；不得靠 import review 或复制函数“走捷径”。

### 工程实现约束（岳 2026-11-14 补充）

1. **仅在已确认的引擎开发任务中改实现。** 复用既有解释器和 build/route/flag/text 链，只修已证明的缺口；不另起并行实现，不为单张图增加特例、候选或评分规则。
2. **控制模块与代码耦合。** 明确输入、输出与模块职责，减少跨模块内部状态依赖；不堆积临时变量、重复派生值和一次性状态。保留能说明含义的命名中间值，不为减少变量而把复杂计算塞进长表达式，也不为了拆函数扩大接口。
3. **工具优先考虑 Rust。** 新增独立工具优先使用 Rust，并复用现有 Rust workspace 与合同；现有解释器的局部修复沿原链进行。算法优化与语言迁移分批，不因使用 Rust 而再造一套绘制引擎；平台边界见 `docs/rust-platform.md`。
4. **审查线与绘制线独立。** 不新增 draw→review 或 review→draw 依赖；共用能力只经 shared 公共合同，shared 变更单独走 `tasks/shared-platform.md` 集成批。派单文件域不重叠，不借共享文件或可变全局状态把两线绑在一起。
5. **代码可读性优先。** 使用清楚的命名、显式步骤和单一职责；可以多写几行，不为节省 token 压缩成难读的一行、嵌套表达式或隐式控制流。

## 2. 公开入口与算法锚

- CLI：`draw`、`edit`、`lint`（layout lint）、`pintable`、`validate`。
- DSH：新增的两个工具仅走离线 `draw compile` 与 `draw lint --snapshot --render`；旧 8 个工具顺序不变，新工具是第 9/10 个，没有 `boardwise_draw_apply`。
- 0.6.0 的绘制门槛仍是：反激 `draw compile` 出 `ok=True`，且岳亲眼看 SVG「一眼认出反激」。机器 `ok=True` 不等于这道人的门槛已经关闭。542 的 P4 已于2026-10-27 同时通过逐脚、lint、主代理/独立代理视觉、岳人眼与重开 `saved_verified`；这只关闭该候选，后续新页仍须各自过三关。
- 任何要交给用户的原理图必须依次过：① 编译/可读性 `ok=True`；② 对照源网表逐脚连通；③ 渲染后逐岛视觉自审。缺一不交付，也不许把失败候选落到真实画布。
- **547 / 548 阶梯（2026-11-07…11-14）的逐批记录已移出本文件。** 任务书在`tasks/547_smart_medicine_box.md` 与 `tasks/548_drawing_capability_ladder.md`；逐批证据在`evidence/548*/`；时间线在 `PROGRESS.md`（grep `548`）。**仍在生效的几何合同**：`seriesBranches`（548B1：封闭五键、恰好两件、id/声明去重、无数字/坐标）、`serviceGroups`（548J）、`railClustering`（548M/M2，power 与 gnd 同策略）——三个键今天仍在 `core/presentationspec.py` 与`engines/drawcompiler.py` 里；语义以 [`docs/draw.md`](../docs/draw.md) 与代码为准，本文件不再逐批复述。
- **547 仍按 G 段暂停收口处理**：不重开 G1，不借辅助成果关闭自动线，也不宣称自动整页或可投板；下一步只做「岳手动关闭重开 `test V4` 后只读比对 → 完整四线 + 卫生检查 → 最终复验」。

## 3. 派单规则

1. 绘图派单写清要解决的读图问题。需要改引擎时另开开发单，每单只补一个通用缺口或集成点，写清文件域、复现基线与相邻测试。
2. **算法与迁移永不同批**：不改共享 import 时顺手调布局，也不在算法批里做 Rust 翻译。
3. 需要 shared 电气合同、parser/model/bridge/CLI 变化时，改走 `tasks/shared-platform.md`的集成锁；不得把 draw→review 边登记成新 legacy。
4. 几何或输出变化必须给前后指纹/图像证据；纯解耦批则要求逐字节或行为等价，不能趁红灯改图。
5. 全量、共享底座与真机串行；真机默认只碰任务书逐字点名的 V4 `test v4`（`test`/`test2` 属 V3 老工程，须显式 `BOARDWISE_WRITE_PROJECTS` 放行；真实工程全禁写）并遵守 R1–R3 与 `bridge-real` 全局锁。本地 commit/合入由 Integrator 按令牌纪律自主执行，push、文件删除与未合入/他人 worktree 清理仍逐次经岳批准；worktree 按 `AGENTS.md` / `docs/workspace-conventions.md` 的已合入及时回收与未合入/删分支批准边界执行。

## 4. 验收与交接

- 小批先跑 `tests/test_540_cli_draw.py` 与对应 drawcompiler/drawapply/lint/edit/pintable邻域；owner 变更另跑 `tests/test_owner_rules.py` 和 layer 守卫。
- DSH draw 改动跑 `dsh-plugin` typecheck/test/build 与 `npm run smoke:draw`；真实 smoke只用公开/合成输入，不连接编辑器，不删除产物。
- 交接必须说明机器闸、逐脚连通、视觉自审各自证据；不适用时写不适用及原因，不能互相替代。
- **基准口径（548O 复盘，2026-11-14）**：`geometry_sha256` 只是**指纹**，证明"没挪动"，不证明"能看"——**不得把「逐字节不变」写成通过**。真基准只有一张：岳接受过的图；在出现之前如实写"没有质量基准"。`docs/draw.md` §Baseline 的 P44 四项按功能关系验收：P1 宿主脚侧/脚序与同组端子对齐、P2 功能组本地旗、P3 无多余绕行及可见连接、P4 功能子组关系与一致对齐；距离和原点跨度逐项记录，不能代替视觉结论。
- **P44 指标勘误（岳 2026-11-14 明确授权）**：以 P44 样例为准，按功能关系修正机械指标。P1 统一距离 30–65 与 P4 原点纵向跨度 ≥60 退役；P44 实测距离为 50/95/70/205/165、原点跨度 265×25，均只作诊断，不设成新阈值。旧候选 RST 的无必要绕行仍是拒因，不能因撤下错误跨度门槛就把旧图放行。
- **勘误（同日）**：`8802d317cfae…` 作废——它是 **548L 自己**的候选（`evidence/548L/README.md:32`，原始值 `evidence/548L/renders/cand1.layout.json:581`），当时已被视觉闸判废；548M 起被当作"默认页逐字节不变"的验收线，548N2/548O 沿用，于是三批的验收合起来只证明了"没变坏"。它也不是"默认页"：那个 spec 带着 `stubLaneReserve: true`，开关全关是 `81557467…`。三批的**能力**读数（旗数、拒因、变异红项）不受影响，失效的只有"以不变当通过"这一句。
- CH343/534 等既有工作已在 `0f638de` 提交，按原任务归属，不因 540 解耦而变成 540 成果。
- Rust 顺序：纯函数/几何、parser/model、review 之后才到 draw；connector/DSH 薄适配可留 TS。

**历史流水指针**：715A–717K 逐批验收、Test V4 修复计划第一轮、0.6.6/0.6.8 各次落点与旧 worktree 档案的原文，见 [绘制手册与索引历史归档](../docs/archive/draw-manual-and-index-history-2026-12.md)。历史通过不自动成为当前验收。

## 当前验收硬规则（每次派单先在任务书写清）

1. **三关不可互替**：① 编译/可读性闸 `ok=True`；② 对照源网表逐脚核对连通（含 NC 与未提及脚，不能把未提及脚冒充显式 NC）；③ 出图后逐岛独立视觉自审。任一关缺失只能写“停止/未验收”，不能把机器绿端成通过。
2. **原生落图不等于离线 plan**：`draw compile`/`edit plan` 的合法候选、`saved_unverified`、fake runner 或假 apply 都不是真机交付；写入必须另有授权并遵守 `boardwise` skill 的 R1–R3 与交付纪律。
3. **指纹不是质量基准**：`geometry_sha256` 只证明没有移动，不证明可读；真基准只有人眼接受过的图。P44 的 P1–P4 按功能关系验收，距离与原点跨度只作诊断，不设成新阈值；无必要绕行仍是拒因。
4. **不把未验收历史写成通过**：P7（`f22507d3d27273da`）仍是失败证据；717G/H 停止态不得被 717F/I 历史通过覆盖；700AO 未开工；700AN 只是硬拒规则，不是整页已验收。验收读数必须来自本批实际证据。
5. **每条规则都有反例**：修一个缺口只改一个通用机制，附相邻负控与至少两项有效变异（先红、恢复后绿且 SHA 一致）；禁止为单张图加特例、放宽判据、删 guard 或扩大预算。

## 当前缺口与下一小批（按优先级）

1. **无污染校准对照实测（丙）已完成实测与 03 独立审查修正**：按长期开发流程总纲 [`docs/draw-development-process.md`](../docs/draw-development-process.md) 执行（全生命周期目标：**初稿生成 C1、修图 C2、审查后的修改 C3** 都要做；通用编译器算法扩充路线已判错）。丙（`ref-calib-1226`）的参考 17 臂、boardwise 辅助链、C2/C3 探针、官方离线 `format validate`、独立尺与 T11「已追平/未达/未证」矩阵，以及 critic-a 盲读与 critic-b 证伪修正均已入库跟踪（证据目录 `docs/verification/ref-calib-1226/`，报告 `REPORT.md`，路径用行内代码）。当前未决项是岳裁定 C1 初稿主路线（R-B / R-C），裁决前不改 `src/` 引擎、不重开 FOC。
2. **`agent-adjusted` 与 `.eprj3` 两条受守卫主链为执行默认**：局部绘制/修图走 `draw move-propose` → `edit plan --move` → `moveblock` → 授权 `edit preview`/`edit apply` → 保存关闭从磁盘重载 → Protel2 逐脚 + `draw lint` + 原生独立视觉；新建整份多页走 `.eprj3` 离线工程生成手册。画图默认零引擎改动；`draw compile` 仅作辅助首稿草稿，拒图或 `recovery.route="agent-adjusted"` 转主链或如实报受阻，严禁扩自动编译/布局/布线器（例外三步见 `AGENTS.md` §0.3）。
3. **审查线优先级与历史停止项纪律**：按岳 2026-12-26 裁定，当前**原理图绘制优先**，审查线暂不独立推进新功能批，仅保留服务绘制的协同接点（01 源/脚号/极性核对、02/03 电气与隔离核对、C3 审查后修改链）。历史 [068D](draw_lightweight_068.md) 追平、`wp-*`/`jointcompile` 扩充与 700AO 只作边界证据；新自动整页任务须岳逐案批准并交新证据，不扩大已停止的 MCU 距离扫描。引用本地产物写行内代码路径，不写 Markdown 链接。

## 常用命令与证据路径

- 离线编译/检查：`boardwise draw compile --circuit C.json --presentation P.json --profiles LIB.json --page-box ...`；落图后 `boardwise draw lint --page <uuid> --snapshot ...`。
- 局部改图主链：`agent-adjusted`（`draw move-propose` → `edit plan --move` → 授权 `edit apply` → 保存关闭从磁盘重载 → Protel2 + `draw lint` + 原生视觉）；辅助活页编译链 `profile → boardwise draw preflight → draw compile → draw plan → draw apply → readback → render → draw lint` 仅用于草稿/受控单页编译；写回均需任务书授权并遵守 R1–R3。
- 局部修改：`draw move-propose`（或 `--layout` 读离线 LayoutPlan）生成工作单，`edit plan --move --work-order` 生成受守卫 ChangePlan，`edit preview` / 经授权 `edit apply`。离线 plan 只读不可执行。
- 证据：`docs/draw.md` 是现行手册，`docs/draw-agent-assets.md` 是资产盘点，`tasks/TASKMAP.md` 按编号查任务状态，`docs/verification/` 是公开验收读数；`evidence/`、`outputs/`、`.tmp_*` 是本地产物指针，不随分支合并。

## 当前待派队列（按优先级）

1. **参考项目校准对照实测（丙）收口与岳裁定 C1 初稿主路线（R-B / R-C）**：参考项目 `easyedatool` 校准批（丙，`ref-calib-1226`）实测与 03 审查修正已完成（见 `docs/verification/ref-calib-1226/REPORT.md`，行内代码路径）。待岳拍板：R-B（参考可选初稿通道 + boardwise 判断核对层；需明确 `.esch2` 内部 T 接与 `CANVAS` 规范化走适配层还是批准最小解析/生成兼容批、S-16/S-20 旗标后处理与闭源边界）还是 R-C（特批窄域非搜索自研构造器挂 `eprj3gen`）；获批后按总纲 Phase 1 立项并做隔离工程宿主重载三关。
2. **全生命周期后续阶段（待丙收口后岳选定，绘制优先）**：按总纲 Phase 1→3 依次推进初稿闭环（Phase 1）→ 修图与画法快照闭环（Phase 2）→ 审查后的修改闭环（Phase 3）；D3 遗留 `BOOT0_N` 改接 `U1.61` 还是改网名属电路设计决定，待设计者确认，不扩大已停止的 MCU 距离扫描。
3. **非当前派单项**：审查线独立新功能批（发版、L4、独立审查扩项）、FOC 整板重画、旧自动编译扩充项均**不在当前队列**；未获岳明确点名与授权一律不开工。

P7 原生回读是未验收历史失败项（布局视觉 **fail**、native symbol art 未验收）：只在岳逐案专项授权时另立专项批处理，不占默认待派第 1 位，也不得写成已验收；拒因与证据见「当前落点（2026-12-09，P7 未验收）」与 `docs/pits.md` 54–60。

## 派单必写清单（本文件 §3/§4 的执行版）

- **对象与复现**：具体电路/网表、页框、输入文件 SHA、现状命令与原始拒因；不写“画得更好看”这类不可证伪目标。
- **文件域**：只列本批将改的具体文件；共享合同/parser/model/bridge/CLI 走 [shared-platform](shared-platform.md) 集成锁，不夹带。
- **单缺口**：先写清复用哪个现有工作单/布局/检查/渲染资产，以及为何不足；不改判据、预算或页框来凑过。
- **机器证据**：列出精确聚焦命令、预期基线、至少两项有效变异（先红、恢复后绿且 SHA 一致）；不以行数或 `ok=True` 代替。
- **逐脚与视觉**：逐脚核对源网表（含 NC/未提及脚与负控）；独立看 `export.render` 图并逐岛写清“这是什么、怎么接、和网表是否对得上”。缺任一关只能交“未验收/停止”。
- **交付与停止线**：同一拒因连续两轮无新证据即停止并交接；写清当前 SHA、真实红绿、未做项与下一最小动作，不把未验收写成通过。

## 复用参照（开工前先看）

- 现行手册：`docs/draw.md`（命令面、preflight、三关、Baseline、700AK/AN、joint service groups、offline move、P7 原生回读）。
- 资产盘点：`docs/draw-agent-assets.md`（工作单、局部操作、数据合同、检查器、证据与缺口）。
- 长期开发流程与路线总纲：[draw-development-process.md](../docs/draw-development-process.md)（C1/C2/C3 全生命周期、阶段门、三阶段交接、三关与真机重载闭环、反虚报与回收站/git/测试纪律）。
- 任务账：`tasks/TASKMAP.md`（按编号查状态）；历史原文：`docs/archive/draw-manual-and-index-history-2026-12.md`。
- 本地产物路径（如 `evidence/...`、`outputs/...`）只写行内代码，不写成 Markdown 链接；能复用的公开读数放 `docs/verification/<批号>/`。
