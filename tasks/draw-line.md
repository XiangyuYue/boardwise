# 绘制线派单入口（540B8）

> **开工前**：绘制线任务**开工前必须加载** `boardwise-draw` skill
> （[`.agents/skills/boardwise-draw/SKILL.md`](../.agents/skills/boardwise-draw/SKILL.md)，与 `.kimi-code/` 副本逐字节相同）；
> 通用 SOP、真机纪律 R1–R3 与交付三关仍以 [`boardwise` skill](../.agents/skills/boardwise/SKILL.md) 为唯一权威。

## 当前落点（2026-11-30，代码基线 `b7162d8`，已推送）

- **`origin/main` = `68cb477`**（审查线的 4 笔已由他们推送）；本线今天 11 笔推到了 `b7162d8`。
  本地 HEAD 比远端多 1 笔，就是这份文档更新本身，**未推**。2026-11-30 共八批入库，验收账在
  [`evidence/FIXLINE/WAVE-639.md`](../evidence/FIXLINE/WAVE-639.md)（本地 gitignored）。
- **本线域已收口**：洞只剩三条，且都要先扩模型（见「待派」第 5 条），不是再派一批能解决的。
- **洞的全账不在本文件**：逐条状态看 `outputs/hole6xx/TRIAGE.md`（636–643 各一份），
  对账口径 `outputs/hole646/INVENTORY.md`（截至 `5e381f6`，**数字已过期**）；
  修复账、本线裁决与整合闸见 [`evidence/FIXLINE/README.md`](../evidence/FIXLINE/README.md) §1/§3/§6。
- **别再照旧清单开工**：639/640/643 的共享 18 条、636B-02、691b 已在 2026-11-30 修完；
  下面「待派」第 5 条只列**还没修的**。

## 待派 / 待做（按优先级）

1. **U-05（要输入才能动）**：`grid=2.5` 归因。八场景 × grid 5.0/2.5 逐行相同，仓库内复现不出；
   需要触发时的 **circuit/presentation（或 `--spec` 路径）、页框、确切命令**。拿到后按
   `evidence/u05/REPORT.md` §三 读每个 module 的 `_lattice_residue`（`drawcompiler:4678` /
   `pagecompiler:5575`）与它自己的 refusal，再决定是否改归因。
2. **U-14 ①（受控写）**：572B 写路径——`place_wire/text/power/netlabel` 各一次 + `doc.save`，
   事后 `delete_primitives` 回收；需单独授权，只碰 `test V4`。
3. **U-14 ②（新缺口）**：4.1.100 没有 `sch_PrimitiveNetLabel` 命名空间（网络标签是
   `sch_PrimitiveAttribute` 的 `Key=='NET'`），`sch.geometry` 的 `netlabels` 段永久 `available:false`
   → `_draw_geometry_readable`（`cli.py:12179`）要求十段全可用，真机上**空页复用闸永远 False**。
   两条出路（connector 派生该段 / Python 受控例外）各需单独一批。
4. **U-14 ③（缺环境）**：566-D-1 同窗口切工程，缺第二个被点名的可动工程（现只有 `test V4` 与一个
   禁地窗口）。
5. **本线域的洞已经收口（2026-11-30 核实）**。此前那张「还开着」的表已作废：`636A-03`
   （`97c2f13` + `21e87b8`）、`636A-04`（`7b7eb26`）、`633A-06`（`882e893`）、`632A-05`（`761aaa0`）、
   `634A-01/02/05/07`、`635A-01`、`633A-04`、`642A-02`、`632A-02`、`645-B-04` 逐条验过，**全部已修**。

   **只剩三条，都要先扩模型，不是一批能扫掉的**：

   | 洞 | 要什么 |
   |---|---|
   | `628A-02` | 母线被辅助绕组按 net-id 序抢走；真判要「同绕组配对」，而 `CircuitSpec` 不记绕组分界 ⇒ 扩 shared 合同（集成锁），需岳点头 |
   | `626A-03` | `ROLES` 词表未扩（披露已加）；真修会改图 |
   | `H639B-2` 的 `straight` 半条 | `TrackSegment` 没有这个字段（ARC 不进图），先扩 parser/geometry |

   **归别线**：`643A-1…9`（`engines/harvest.py`）与 `640A-N2`（`engines/checkup.py`）属 review 域，
   岳 2026-11-30 明示「审查线有人做」。文法值语义的其余项（`630A`/`631A` 家族）与标题栏接线见
   [`tasks/644_title_block_wiring.md`](../tasks/644_title_block_wiring.md)。

## 近期完成（2026-11-30）

- **收尾三笔**（本线域最后三处）：`633A-06` 禁地判据下沉到**物件级**（本体/脚尖/文字全集/导线段
  逐子段裁剪，帧级判据原样保留，一禁地一模块一条不重复）；`636A-03` 的残留半条——把
  `packing-unsat/truncated/rejected` 三个 kind 接进具名优先表（裁决未动，只让它们可见）；
  `632A-05` 在 `docs/schematic-style-spec.md` 补「S-01 的四种写法」对照表。
- **共享半段 18 条**（639/640/643 里 owner=shared 的全部）：`core/{connection,netpath,measure,
  livepath,interconnect,model}.py`。病根一句话——**把「读不出」折成「0 / 没有」，于是
  `INDETERMINATE` 被洗成干净的 `NOT_PROVEN`**；或把「声明自相矛盾」当「声明说了算」（静默删铜）。
- **636B-02**：删掉零生产读者的 `derive_archipelago_ports`，测试改钉 `islandlayout.island_subgraphs`
  的投影，并加了「表 ≡ `__all__` − 错误类」自检。
- **691b**：全目录闸抓到 `test_145d` 14 红（691 的回归），只改夹具修掉，`drawapply.py` 未动。
- **全目录闸**：`23 failed, 14706 passed, 23 skipped, 2 xfailed, 4 errors`；27 红逐条回勾与本轮无关
  （14 条已由 691b 修，其余归别条线的未提交改动或环境）。**教训**：闸的范围按调用图算，
  不按「本批改了哪些文件」算——固定 149 文件子集漏掉了 145d。
- **更早**（U 系列结单、572B 真机回读、623–626 挖洞、565/570/571/572 修复）：读数在 `PROGRESS.md`
  与 `evidence/*/`，本文件不再展开。

## 1. 业务边界

| 可以派给 draw 线 | 不应夹带 |
|---|---|
| PresentationSpec、LayoutPlan/PageLayoutPlan、岛/archipelago、候选/verify | review 的 Finding、severity、triage/finalize 或报告结论 |
| 布局/布线、文字/旗标、pageframe/textmetrics、draw apply/lint | shared parser/model/bridge 的顺手重写 |
| edit 引擎与画布写侧（edit 不另设第三业务线） | 复制 rules.facts / rules.decap 的电气判断 |
| `commands/draw.py` 的 draw/edit/layout-lint/pintable/validate 注册分派 | review/shared 命令或 apply 的新 DSH 暴露 |
| DSH 离线 `boardwise_draw_compile` / `boardwise_draw_lint` | live page、daemon、apply 或 TS 侧业务判断 |

依赖方向只能是 **draw → shared / draw**。地网域/自动网名、NC/引脚连通、去耦库存与
CapDecision 只从 shared 公共合同读取；不得靠 import review 或复制函数“走捷径”。

### 工程实现约束（岳 2026-11-14 补充）

1. **复用现有解释器与绘制规则。** 优先在既有解释器、build/route/flag/text 链上优化，
   不另起解释器或并行规则体系，不用第二套实现绕开现有缺口。
2. **控制模块与代码耦合。** 明确输入、输出与模块职责，减少跨模块内部状态依赖；
   不堆积临时变量、重复派生值和一次性状态。保留能说明含义的命名中间值，
   不为减少变量而把复杂计算塞进长表达式，也不为了拆函数扩大接口。
3. **工具优先考虑 Rust。** 新增独立工具优先使用 Rust，并复用现有 Rust workspace 与合同；
   现有解释器的局部修复沿原链进行。算法优化与语言迁移分批，
   不因使用 Rust 而再造一套绘制引擎；平台边界见 `docs/rust-platform.md`。
4. **审查线与绘制线独立。** 不新增 draw→review 或 review→draw 依赖；
   共用能力只经 shared 公共合同，shared 变更单独走 `tasks/shared-platform.md` 集成批。
   派单文件域不重叠，不借共享文件或可变全局状态把两线绑在一起。
5. **代码可读性优先。** 使用清楚的命名、显式步骤和单一职责；可以多写几行，
   不为节省 token 压缩成难读的一行、嵌套表达式或隐式控制流。

## 2. 公开入口与算法锚

- CLI：`draw`、`edit`、`lint`（layout lint）、`pintable`、`validate`。
- DSH：新增的两个工具仅走离线 `draw compile` 与 `draw lint --snapshot --render`；
  旧 8 个工具顺序不变，新工具是第 9/10 个，没有 `boardwise_draw_apply`。
- 0.6.0 的绘制门槛仍是：反激 `draw compile` 出 `ok=True`，且岳亲眼看 SVG
  「一眼认出反激」。机器 `ok=True` 不等于这道人的门槛已经关闭。542 的 P4 已于
  2026-10-27 同时通过逐脚、lint、主代理/独立代理视觉、岳人眼与重开 `saved_verified`；
  这只关闭该候选，后续新页仍须各自过三关。
- 任何要交给用户的原理图必须依次过：① 编译/可读性 `ok=True`；② 对照源网表逐脚连通；
  ③ 渲染后逐岛视觉自审。缺一不交付，也不许把失败候选落到真实画布。
- **547 / 548 阶梯（2026-11-07…11-14）的逐批记录已移出本文件。** 任务书在
  `tasks/547_smart_medicine_box.md` 与 `tasks/548_drawing_capability_ladder.md`；逐批证据在
  `evidence/548*/`；时间线在 `PROGRESS.md`（grep `548`）。**仍在生效的几何合同**：
  `seriesBranches`（548B1：封闭五键、恰好两件、id/声明去重、无数字/坐标）、`serviceGroups`（548J）、
  `railClustering`（548M/M2，power 与 gnd 同策略）——三个键今天仍在 `core/presentationspec.py` 与
  `engines/drawcompiler.py` 里；语义以 [`docs/draw.md`](../docs/draw.md) 与代码为准，本文件不再逐批复述。
- **547 仍按 G 段暂停收口处理**：不重开 G1，不借辅助成果关闭自动线，也不宣称自动整页或可投板；
  下一步只做「岳手动关闭重开 `test V4` 后只读比对 → 完整四线 + 卫生检查 → 最终复验」。


## 3. 派单规则

1. 一张派单只写一个算法缺口或一个集成点，先写文件域、基线与相邻测试。
2. **算法与迁移永不同批**：不改共享 import 时顺手调布局，也不在算法批里做 Rust 翻译。
3. 需要 shared 电气合同、parser/model/bridge/CLI 变化时，改走 `tasks/shared-platform.md`
   的集成锁；不得把 draw→review 边登记成新 legacy。
4. 几何或输出变化必须给前后指纹/图像证据；纯解耦批则要求逐字节或行为等价，不能趁红灯改图。
5. 全量、共享底座与真机串行；真机只碰任务书逐字点名的 `test`/`test2`。删除、git 写、
   push、发布和 worktree 操作逐次问岳。

## 4. 验收与交接

- 小批先跑 `tests/test_540_cli_draw.py` 与对应 drawcompiler/drawapply/lint/edit/pintable
  邻域；owner 变更另跑 `tests/test_owner_rules.py` 和 layer 守卫。
- DSH draw 改动跑 `dsh-plugin` typecheck/test/build 与 `npm run smoke:draw`；真实 smoke
  只用公开/合成输入，不连接编辑器，不删除产物。
- 交接必须说明机器闸、逐脚连通、视觉自审各自证据；不适用时写不适用及原因，不能互相替代。
- **基准口径（548O 复盘，2026-11-14）**：`geometry_sha256` 只是**指纹**，证明"没挪动"，
  不证明"能看"——**不得把「逐字节不变」写成通过**。真基准只有一张：岳接受过的图；在出现
  之前如实写"没有质量基准"。`docs/draw.md` §Baseline 的 P44 四项按功能关系验收：
  P1 宿主脚侧/脚序与同组端子对齐、P2 功能组本地旗、P3 无多余绕行及可见连接、
  P4 功能子组关系与一致对齐；距离和原点跨度逐项记录，不能代替视觉结论。
- **P44 指标勘误（岳 2026-11-14 明确授权）**：以 P44 样例为准，按功能关系修正机械指标。
  P1 统一距离 30–65 与 P4 原点纵向跨度 ≥60 退役；P44 实测距离为 50/95/70/205/165、
  原点跨度 265×25，均只作诊断，不设成新阈值。旧候选 RST 的无必要绕行仍是拒因，
  不能因撤下错误跨度门槛就把旧图放行。
- **勘误（同日）**：`8802d317cfae…` 作废——它是 **548L 自己**的候选（`evidence/548L/README.md:32`，
  原始值 `evidence/548L/renders/cand1.layout.json:581`），当时已被视觉闸判废；548M 起被当作
  "默认页逐字节不变"的验收线，548N2/548O 沿用，于是三批的验收合起来只证明了"没变坏"。
  它也不是"默认页"：那个 spec 带着 `stubLaneReserve: true`，开关全关是 `81557467…`。
  三批的**能力**读数（旗数、拒因、变异红项）不受影响，失效的只有"以不变当通过"这一句。
- CH343/534 等既有工作已在 `0f638de` 提交，按原任务归属，不因 540 解耦而变成 540 成果。
- Rust 顺序：纯函数/几何、parser/model、review 之后才到 draw；connector/DSH 薄适配可留 TS。

**当前 worktree 状态**：542 经岳批准使用 `E:\boardwise-wt-draw` / `drawing-line`；
`E:\boardwise` 主工作区及其未提交 201H 文件保留，`E:\boardwise-wt520` 仍是只读证据档案。
542 P0 已冻结；后续隔离仍须先写清路径、分支、owner、集成锁和证据保留并逐次申请。
