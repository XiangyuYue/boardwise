# 审查线派单入口（540B8）

> 这是 review 线的任务路由，不复制规则规格。操作 SOP 以 `.agents/skills/boardwise/SKILL.md`
> 为准；现状与证据以 `tasks/540b_review_draw_decoupling.md` 和
> `evidence/540/b-behavior-equivalence.md` 为准。

## 1. 业务边界

| 可以派给 review 线 | 不应夹带 |
|---|---|
| `rules/**`（shared 的 `rules.base`/`rules.values` 除外） | 布局、布线、旗标、文字几何或绘制算法 |
| checkup、PCB review、证据/覆盖、review-read、triage/finalize、ReviewReport | `engines/draw*`、`core/layoutplan.py` 等 draw 内部 |
| parts/BOM/datasheet/catalog/harvest 等资料与器件链 | shared parser/model/bridge 的“顺手优化” |
| `commands/review.py` 的审查命令注册/分派 | 其他 19 个顶层命令的注册或 DSH draw 工具 |

依赖方向只能是 **review → shared / review**。不得新增 review→draw；shared 不能反向
import review。Finding、severity、mode 与报告措辞仍归 review；B1–B3 下沉的命名、
引脚连通、去耦库存和 CapDecision 是 shared 合同，不能在规则里复制第二份。

## 2. 公开入口

- CLI：`review`、`checkup`、`need-datasheet`、`triage`、`triage-batch`、
  - 跨板 3D 组装干涉独立模块入口（asm3d-01，未改顶层 shared `cli.py`）：`python -m boardwise.assembly3d ...`，详见 `docs/assembly3d.md`。
  `review-evidence`、`review-read`、`review-eval`、`review-mark`、`pcb`（子命令 `gate`，038Y5
  只读闸）、`parts`、`bom`。
- DSH：现有 review 工具名保持；`review finalize` 的 Session receipt 与 delivery gate 不变。
- 共享输入：公开导出 / DesignModel / CircuitSpec / DesignIntent / 部件货架；输出是报告与
  审查证据，不是 LayoutPlan 的内部对象。

## 3. 派单规则

1. 一张派单只写一个缺口和一个文件域，先列允许文件与相邻测试；不夹带 shared 或 draw 改动。
2. 确需改 shared parser/model/bridge/core/CLI 时，停止按普通 review 批处理，改走
   `tasks/shared-platform.md` 的集成锁；审查规则变化与迁移不得同批。
3. 规则语义、严重度或 verdict 变化必须先有行为证据和反例；纯解耦批不得借测试红灯改判。
4. 全量 pytest 一次只跑一轮，`-n 6 --dist loadfile`（单 run 上限 6）且每批独立 basetemp；真机操作串行，
   默认只碰任务书逐字点名的 V4 `test v4`（`test`/`test2` 老工程须显式放行），真实工程不写。
5. git 写与删除按 `AGENTS.md` 红线 1 分区执行（任务 worktree 白名单内自主小批 commit；主仓 commit 逐笔令牌；**push/发布逐次经岳批准**）；删除一律进回收站，删分支与未合入 worktree 回收须岳批准（已合入且干净的 swarm/任务 worktree 由 Integrator 按规回收）。

## 4. 验收与交接

- 小批先跑 `tests/test_540_cli_review.py`、对应规则/报告邻域和 `tests/test_owner_rules.py`；
  shared 边界改动另跑 `tests/test_540_shared_{naming,connectivity,decap}.py`。
- 最终串行验收包含全量 Python、connector、DSH 和（540C 后）Rust；邻域读数不能写成全量。
- 交接写清：行为基线、实际命令与读数、变异及 SHA-256 恢复、未覆盖项、后续依赖。
- #87/#88 验收矩阵与四视图锚见 `tasks/issue-87-88-acceptance.md`；#87④已由 `d2130b7` 落地
  并于 2026-11-06 复核（289 Python + 2 Rust，限 `pcb-voltage-spacing`），②仍开放、
  ⑤仅离线替代，**整单不关**；#88 的 1/295、四视图及 55=14+35+6 已获提出人确认并关单，
  `element_ids` 唯一性另立。
- 当前路线债：0.6.0 的 200A/B/C 仍按 `tasks/528_060_gate.md` 验收；540B 不替它们报完成。
- Rust 顺序保持纯函数/几何 → parser/model → review 规则与编排，不提前批量翻译。当前计划见 `tasks/621_review_rust_migration.md`：621A/B/C/D1–D5 已完成/评估完成，621D6/D7 已完成。`rule` 域一次产出 VoltageSpacing 整规则判定（几何+判据进程内复用，`_spacing_batch`/`_clearance_batch` 退役），ROBOT off=require=冻结 SHA、11 合成形状真二进制 11/11，require median **0.8114915s** 首次低于 off 1.4299095s。默认仍 off，auto/exe/pip 已开放/携带：621E1 四档发现+版本握手（异版具名拒不购物），exe/pip 同件 off==require 逐字节一致；621E2 auto 开放（原子整块回退、零污染、rules_errored 空，D6 deferred 回退从零完整 build），默认仍 off 不切换。D7 验收见 `tasks/621d7_voltage_spacing_rule.md` §7，E1/E2 见各自任务书；§4 剩余候选评估完成——unproven/triage/report 不排产，livepath 仅在 shared-platform 独立批低优先级排产；621E4 退役方案成文待批（`tasks/621e_retirement_plan.md`）。621E5 默认切换已落地：**默认 auto**（优先 Rust、具名失败回退 Python，off 保留显式）。ROBOT default==off==require 逐字节一致、无二进制默认==off 零污染；集成全量 13844 passed/19 failed（42:52），默认切换零后端敏感新红，126a 指纹重钉（15 passed）；connector 926、DSH 218、Rust 392 全绿。剩余：默认切换发布件验收、发布验收后逐切片退役、其他线 18 条全量红项 owner 处置。

**当前工作区裁决（岳 2026-12-12 立、2026-12-22 更新 swarm 默认）**：自 2026-12-22 起，子代理与 swarm
派单默认在任务 worktree 的非 `main` 分支开发（由主代理 `swarm_task.py claim` 建 worktree 与
`.boardwise-task.json` 白名单），取代 12-12「审查线后续直接在主仓 `main` 开发」的常规口径；只有岳另行
逐字点名的主仓集成批才直接在主仓 `main` 作业。12-12 其余边界继续有效：主仓作业时审查与绘制按任务书
文件域/hunk 归属隔离、互不改他人未提交文件；旧 `E:\boardwise\.tmp_review_line` 只标记废弃，不自动回收；
shared 集成、全量测试与真机仍由 `tasks/shared-platform.md` 串行；证据区不按名字清理；派单任务 worktree
的新增由主代理 `claim` 登记执行，`git worktree remove/prune` 与分支删除仍逐次经岳明确批准。

## 5. 当前任务入口（2026-12-23 更新）

- **`v0.6.9-rc.2` 预发布已发布**（`prerelease=true`，tag `dce1257`；说明与验证记录见 `docs/releases/v0.6.9-rc.2.md`、`docs/releases/v0.6.9-rc.2-verification.md`）。本周期审查收尾已落：多 PCB 未分区 `footprintScope.checked: false` 门控与 `completion.verdict` 门控、`boardEndpoints` 进 `board-report.md`/`report.md` 与 resume 实时补算（merge `4e18bbe`）、重号 `net.pins` 截断只读评估（`docs/verification/dup-net-pins-assessment-1223.md`，保留不改 parser）、`_rust` 二进制同步（`test_621d2` 51 passed）。L2 一次通过（pytest 538 passed / 1 skipped，三组件全绿）；**未跑 L3、L4 未通过（基线 8/14）**。
- **当前已知审查边界与候选进度（本地 `main`，未 push）**：本轮经岳授权由主代理自行分发并已本地合入（前一轮 L2 `release-4621ee418f` 与 R3 波次 L2 `release-7e25003269` 均通过，后者精选 Python `1680 passed / 0 failed / 1 skipped`、connector/dsh/rust 三组件全过；未跑 L3、未 push）——R1（`unproven` 截断原因分桶 additive 披露、`boardEndpoints` 入 schema 与文档、`test_200a` 按 068Q5 合同修复）、R2（triage disposition `explained`/`accepted` 与 `contextHash` 自动重开，DSH `boardwise_review_read` 增 `warningDispositionSummary` 节、`boardwise_triage_batch` 透传闭环）、R4①（`conn-optocoupler-shared-return` 补显式导电跨接共地检测与 `Boardwise.Isolation` 豁免，`BUILTIN_RULES` 仍 24 条）均已本地合入。R3 采用「并列事实视图」已本地合入（merge `e23d9d2`）：新增 `DesignModel.placement_pin_view`（默认 `{}`，报告挂 `board_report.placementPinView` 及 Markdown 尾部小节），覆盖非 552 多单元重号全集（含第 2+ 放置实例），`pins` 取自各实例自身解析；**刻意不改 `net.pins` 截断、`unproven_nets` 与 `run_review` findings**，以避免把截断视图改写成「一脚多网」或洗白既有结论；621 的 4 个模型 `asdict`/fixture 基线哈希已在 `9271abd` 按独立推导重钉（`220 passed`）。R4② L4 已完成当前代码复评（merge `4c62f51`，报告 `docs/verification/l4-recheck-1223/REPORT.md`）：12-15 解封后回归 39/41 执行 39/39 相符、补测 13/14 执行 13/13 相符（历史 `8/14` 是执行项数非得分，首轮补测为 8/14 执行 8/8 相符）、fresh 解封后 9/9 执行 9/9 相符；历史首封盲测原值仍为 **8/9 执行 7/8 相符**（已解封不冒充新盲测）；历史签核 `24/57`、`19/19`、完整铜阻 `0/25`、8 条待解释；**`l4Passed=false`**（高风险召回与例外误报分母均为 0，缺**工程师签核的新独立高风险真值与合法例外**，AI 不可伪造；671 个 evidence 文件 SHA 前后不变）。仍未做/待岳逐项裁定：R5 正式版/push/connector bump/`origin` URL/根目录历史 untracked 残留清理与 L3 全量授权；live/真机审查路径本轮未新验。

- [M9 后续复验](../outputs/review/l4_next/acceptance.md)完成历史位号核查、阻值双证据、信号接口、器件工况与串联铜损开发。定向 L2 通过 1,513 项。独立新样本首次执行 8/9，7 项相符，解封后修复回归 9/9。**L4 未通过**，独立高风险真值与实际板况仍缺证。[逐项证据](../outputs/review/l4_next/index.html)和[工程核对清单](../outputs/review/l4_next/engineering.xlsx)可按位号、板和证据状态核对。

- [M4–M9 供电与功能联合审查](l4_usage.md)已接入离线 `review` 和 `checkup`。定向 L2 通过 1086 项，随 v0.6.8-rc.1 预发布候选打包。**L4 未通过**。独立补测执行 8/14，高风险缺陷召回缺少真值。[逐项核对](../outputs/review/l4/index.html)可筛选首次盲测、已见样本回归和独立补测。[验收记录](../outputs/review/l4/acceptance.md)列出定量边界、历史漏检和复跑证据。

- [审查线资产索引](../docs/review-assets.md)记录供电与功能审查的模块责任、真实消费路径、扩展器件与工况的改动入口及定向测试。它是源码导航，不替代任务验收或独立留出真值；当前 L4 仍未通过。
- [多入口供电与切换](power_m2c.md)已完成离线验收。[10 个可切换案例](../outputs/review/power_m2c/index.html)可查看入口间回供、逐负载供电和单点开路。[验收记录](../outputs/review/power_m2c/acceptance.md)列出证据和适用边界。定向 L2 通过 676 项，纳入 v0.6.8-rc.1。

- [指定工况下的供电方向与反向回供](power_m2b.md)已完成离线验收。[11 组接线和工况](../outputs/review/power_m2b/index.html)可切换单点开路，核对进出引脚与手册依据。定向 L2 通过 549 项，纳入 v0.6.8-rc.1。

- [受控供电路径 · 开关与 MOSFET](power_m2a.md)已完成离线验收。[五组接线对照](../outputs/review/power_m2a/index.html)可以查看通流假设、单点开路与保护件所在支路的关系。定向 L2 通过 488 项，纳入 v0.6.8-rc.1。

- [第一里程碑 · 主动审查供电路径](power_m1.md)已接入 `review` 和 `checkup`。可查看[三种装配状态的实测结果](../outputs/review/power_m1/index.html)和[验收范围](../outputs/review/power_m1/acceptance.md)。离线验收完成，随 v0.6.8-rc.1 预发布候选打包。

- [068Q2e 逐负载保护路径](review_quality_068q2e.md)已接入 `review-net --protection`，可查旁路、反向回供及单个器件开路的影响。
- [068Q2f 标称阻值](review_quality_068q2f.md)提供显式严格核对。[068Q4 选型免审](review_quality_068q4.md)限定决定的作用范围。[068Q5 首页](review_quality_068q5.md)已接入整板报告和安规计划，人工一分钟阅读验收待做。

- **0.6.8 开发重点（在途）**　[068Q 审查质量与可复现性](review_quality_068.md) 按[滚动排期](SCHEDULE.md)拆批。[首批基线](review_quality_068q1.md)已补齐[晶振负载证据](review_quality_068q1b.md)，[068Q1c](review_quality_068q1c.md)独立验证了主控供电与必接脚。[068Q1d](review_quality_068q1d.md)验证主回路铜颈定位与铜损缺证处理。[068Q1e](review_quality_068q1e.md)验证矩形焊盘最近对迁移、异层投影与绝缘缺证处理。[068Q1f](review_quality_068q1f.md)核对保护旁路、反向回供和单点开路的逐负载影响。[068Q1g](review_quality_068q1g.md)已按对象汇总五批开发集证据。[068Q1i](review_quality_068q1i.md)已恢复安规分派和联合回归。[068Q2a](review_quality_068q2a.md)已在开发集逐对核对实际铺铜。[068Q3](review_quality_068q3.md)固定了五批开发样本和独立留出清单，提供[逐项差异与成本](../outputs/review/068q3/run-2/report.html)。留出样本待独立复验。[068Q2b](review_quality_068q2b.md)已在 `pcb net-path` 接入可选的过孔和实际填充证据，见[逐板对照](../outputs/review/068q2b/final-1/report.html)。[068Q2c](review_quality_068q2c.md)已接入 `pcb power-loop`，见[九组主回路对照](../outputs/review/068q2c/final-1/report.md)。[068Q2d](review_quality_068q2d.md)已接入 `pcb net-clearance`，见[十二组跨网对照](../outputs/review/068q2d/report.html)。保留[产品安规专题](review_safety_068.md)的开关及证据要求，沿用现有板级结论和交付校验。

- **大工程 checkup 与提交前挖洞（2026-12-13，集成验收完成、未发布）**：B01–B11 与 DSH
  参数透传已验收，board/timings/progress 三视图、resume 续跑与 review-read 的 run-state
  过滤同批落地。**B12 暂缓、B13 未做**；**B14 只有一次** 82.752 s「停止到重连」V4 受控
  复验，**重连 ≠ 续跑，真实宿主 resume 未验**。性能：decap 9.12→3.75 s 约 59%，
  **80% 门槛未达，不得省略**。四个挖洞（KiCad 组合身份、review-read 覆盖 progress/partial、
  superseded 证据核验、DSH 参数保真）与官方路径 sentinel（17→22）已修：聚焦 341、Rust 636、
  sentinel 9。终轮 Python **3 failed / 16356 passed / 21 skipped / 1 xfailed**
  （added=0、resolved=208、persistent=3）、connector **983**、DSH **372/8/1**（8 条归绘制
  workflow）、Rust 全过；3 红为 POSIX `chmod` 环境 1 条 + 绘制引擎哈希 2 条。任务书
  `tasks/large_project_checkup_plan.md`，证据 `evidence/review-preflight/main-triage.md`。

- **LCEDA 官方只读通道**：[五项命令与实机验收](lceda_cli_acceptance.md)、
  [原理图网表迁移](lceda_cli_netlist_file.md)、[多页 ZIP 选图](lceda_cli_render_zip.md)。
  `review-official-evidence` 保留原生 DRC 默认行为；显式网表与
  [原生渲染证据](lceda_cli_review_render_live.md)均独立于规则和板级结论。render 的 P1 离线
  验收为 Python **442 passed**、DSH **94 passed**，P2 真实 CLI 与真实 DSH 均已完成
  `channel=render`：PNG 148,377 B、SHA 前缀 `974bc5fa0c37a840`，合并只改 officialCli，
  verdict 仍 incomplete。证据 `evidence/lceda-cli-review-render/P1-OFFLINE.md`、`P2-CLI.md`、
  `P2-DSH.md`；P3a/P3b 已完成（见下项），隔离插件未发布。全工具同源 review_read 投影、
  真实宿主大响应、其他页/布局、多板、CBB 与逐脚另批。按模块检查差分、10 A 铜宽/厚、MOS 损耗仍另批。
  插件变更只在会话边界做，不再于长会话热切换后压缩重放。

- **P3 传输/bridge 与 P4 集成（2026-12-13，本批范围完成，发布未通过）**：P3a 真实 OS
  大响应回归与失败负例完成，生产零改动，真实宿主 >8 MiB 未实测；P3b 已做真实 deny →
  initial receipt `seq=1461` → 显式 bridge exit 0，9 页+3 PCB、焦点恢复，顶层只有 evidence
  变化。701–706 串行复验后统一四线：Python 211 failed/15986 passed，connector 983，
  DSH 360/8/1（typecheck/build 过），Rust 392/4 ignored。207 个 Python 红为旧 Rust 二进制
  混版，4 个为绘制/POSIX；DSH 8 红归绘制注册/gate，本批无新红，不陪跑。详见
  `evidence/lceda-cli-p3p4/INTEGRATION.md`。
- **706 视图：区分原理图空模型与独立 PCB 检查（已按 hunk 集成主树）**：首报和旧报告重判
  只限定原理图措辞，不改 findings/verdict/退出码。先红 5/12 → 17/17，邻域 165/1；主代理
  变异 4/13 与 2/15，恢复后 17/17。706 留档仍为 0 ERROR/59 WARN/21 INFO、incomplete/3，
  证据 `evidence/lceda-cli-p3p4/706-view-main.md`，任务书 `tasks/review_view_scope.md`。
- **706 近零占位孔跨层误报修复（已在 HEAD，P4 复验 324 passed/1 skipped）**：`_pad_hole()`
  只把 `ROUND + width=height=0.03937 mil`（1e-6 容差）归一化为无孔，真实 ROUND/SLOT/其它
  正孔径不变。历史影响面 380/1、两项变异与真实归档差分保留：8 条焊盘重叠 ERROR、11 条跨层
  器件间距 WARN、另 8 条跨层丝印 WARN 消失，新增 0；0 ERROR/59 WARN/21 INFO、incomplete/3，
  不称 GREEN。其他 finding 未逐条定性，`.eprj2/.eprj3`、CBB、多板、新真机与 Rust 未覆盖。
  任务书 `tasks/706_near_zero_hole_placeholder.md`，本轮证据 `evidence/lceda-cli-p3p4/706-near-zero.md`。

- **702–705 外部审查误报与安装链修复（已在 HEAD，P4 联合复验 613 passed）**：702 仅显式
  False/No 声明不转 PCB，未知不豁免；703 anti-pad 仍要求参考层、同一 pour、异网和整体区间，
  普通 void/第三 pour 不豁免；704 install-skill 默认 all 不写工作区，显式 dsh 才写 `.agents`；
  705 declared 仍 WARN、仅网名启发式降 INFO。历史联合 645/1 与变异保留，本轮 613 passed；
  外部原始归档未提供，层映射/GND 孤岛不宣称修复，17 份 parse-failed 仍需错误明细/样本。
  全量已跑但其他线红项不掩藏，未发布。

- **701 器件资料硬流程（已在 HEAD，P4 Python 复验 350 passed）**：attempts 只记录
  search-unresolved/read-unresolved，不写 facts/货架、不清 needs、不动 verdict；DSH 最终
  finalize 仍要求同 Session、同报告、完整 needs 覆盖，offline 只免网络搜索，initial/partial
  不受影响。历史 Python 310、DSH 279/1 与两处变异保留；本轮 Python 350，DSH 有 8 条
  绘制注册/gate 归属红项，不写成 DSH 全绿。全量与 connector/Rust 已按 P4 汇总，未发布。

- **038U1/U2 记录一致性**：已完成并提交 `d0275ae`，合同与验收记录见
  `tasks/038u_record_consistency.md` 和 `tasks/038u2_document_tombstones.md`。
- **038V 焊盘形状间距修正（实现与验收完成，已随 `683a526` 提交）**：任务书为
  `tasks/038v_pad_shape_clearance.md`。圆盘/长圆改为精确胶囊，非圆椭圆采用有界外接 32 边形；
  `pad_corners()` 的外接框公开合同不变。全量 9509 passed / 25 skipped / 2 个既有 Windows 环境失败；
  connector、DSH、Rust 均通过，未跑原始 PCB-A 或真机。
- **041 S1 跨板网络实例（实现与验收完成）**：合同与证据见
  `tasks/041s1_net_instances.md`。真实 uuid 的 NetInstance/unproven_edges、checkup/review 披露和
  triage 保守归属已落地；多板 DRC 叶子无板身份，统一不归属。全量 9542 passed / 25 skipped /
  2 个既有 Windows 环境失败，connector、DSH、Rust 均通过；S1 本身不含声明读取器或 proven 边。
- **041 S2 显式声明读取（实现与离线验收完成）**：合同与证据见
  `tasks/041s2_interconnect.md`。`review <file>` / `checkup --file` 新增显式 `--interconnect`，
  严格校验后只在报告中披露 proven 边，不合并网表、不改 findings/severity/verdict；空路径、坏文件、
  错误板身份、live/PCB/finalize/在线均拒绝。真实 3 板与 2 板 `.epro2` 均完成双报告对拍；
  最终全量 **9682 passed / 25 skipped / 2 个既有 Windows 环境失败**；connector、DSH、Rust 均通过。
  S3 宿主交叉验证继续暂缓，S4 必须先有真实板间证据。
- **038W PAD_NET 每脚网络判优（已随 `cdff88b` 提交）**：合同见 `tasks/038w_pad_net_journal.md`。
  每脚投影复用 038U 原子视图的同一 ticket/client 判优，改板前的旧网不再靠 `setdefault` 获胜；
  不改规则、CLI 参数与报告 schema。
- **038X 默认货架绝对路径与缺失披露（已随 `cdff88b` 提交）**：合同见
  `tasks/038x_shelf_resolution.md`。非 frozen 的默认读写统一改用 `resources.parts_library()`
  绝对路径，只读入口显式披露货架缺失，`load_parts` 的「缺文件可建空架」底层合同不变。
- **038Y PCB 几何三规则 + 只读 `pcb gate`（Y1–Y5 已随 `d422e7a` 提交）**：
  任务书 `tasks/038y1_pad_copper_overlap.md`、`tasks/038y2_pad_overlap_rule.md`、
  `tasks/038y3a_pad_ink_overlap.md`、`tasks/038y3b_silk_on_foreign_pad.md`、
  `tasks/038y4_silk_under_body.md`、`tasks/038y5_pcb_gate.md`（autofix 另见
  `tasks/038y6_silk_autofix.md`，**暂缓**）。联合读数 **1505 passed / 2 skipped**（不是全量）；
  两条既有归档 4 板实跑 WARN=0、近似披露 INFO 4，**不能写成所有板干净**。
  038Y5L/M/N 已完成 test V4 在线验收：活动页拒绝、PCB1/2 严格 DRC 各 1 错得 RED 且不继续
  checkup；第三板天然 DRC=0 后新鲜 checkup 真跑，因工程自身 26 ERROR、缺手册/分诊与
  boardsEmpty 得 INCOMPLETE/exit 3，不是 GREEN。DRC 清洁后的在线 checkup 已补齐；V3 与天然
  GREEN 仍待合适授权样本。证据 `outputs/review/038y5l/`、`038y5m/`、`038y5n/`，任务书
  `tasks/038y5l_pcb_gate_live.md`、`tasks/038y5m_pcb_gate_checkup_live.md`、
  `tasks/038y5n_pcb_gate_third_live.md`。
- **038Z1 test V4 真实三板骨架对拍（2026-11-15）**：两次 117295 B 导出哈希不同，
  只报语义对拍；离线/在线均 exit 1，57 条自有 findings 一致，三板各 35 checks、findings
  20/20/9，逐板字段与 crossView 一致。三板全 0 器件、铜层 2/0/0，不声称真实非空多板或
  真实多文件守卫；真实 NC、缺省 yAxisDirection 继续等样本。任务书
  `tasks/038z1_v4_live_archive_differential.md`，证据 `outputs/review/038z1/differential.json`。
- **529 去耦 mid 容值带（已随 `cdff88b` 提交）**：合同见 `tasks/529_decap_mid_band.md`。
  2.2/4.7µF 落入 mid 档，191D 的临时收窄按原判据回退，全 bulk 输入档保留 INFO 特例；
  四个距离阈值 `200/300/800/200` 不动。
- **527C2 跨视图几何分类与全部位号（已随 `cdff88b` 提交）**：合同见
  `tasks/527c2_cross_view_geometry.md`。lonely-pin 的 note 按几何分「没画线 / 网名不同 /
  落位嫌疑」并点名全部位号；`min_pins` 仍为 3，哪一侧电气结论更有权威不变。
- **541 运行时闸（R1/R2/R4 strict 已随 `cdff88b`；R3/I/R4 隔离实载）**：
  R3 `dsh-plugin/src/review-stage-gate.ts` 提供显式 out、receipt+callId 检查点、跨目录欠账拒绝和
  30 分钟/60 model steps 预算；541I 复用 protocol 唯一目录的 `--read-only` 并补 tool-gap。
  541R4 让 error `tool/result` 只清 pending、不记深挖/检查点。联合 DSH **169 passed / 1 skipped**，
  主代理独立变异均先红且哈希恢复；Python 目录闸 **36 passed**。隔离 DSH 0.2.2-rc.3 已验文件收据
  不解锁、initial/partial 解锁、跨目录欠账与 tool-gap；桌面 profile 未部署，任意宿主文件解析不覆盖。
  任务书 `tasks/541r3_dsh_stage_gate.md`、`tasks/541i_public_interface_allowlist.md`、
  `tasks/541r4_dsh_error_result_fold.md`，实载 `.tmp_541_live/session-4-events.jsonl`。
- 以上批次的最终全量 **9893 passed / 25 skipped / 14 failed / 1 warning**。
  其中 12 条是工作树既有货架数据漂移，2 条是既有 Windows 环境失败，不宣称全量全绿；
  connector、DSH、Rust 均通过。
- 新版宿主能力探针仍等明确的 4.1.94+ 测试环境和授权非空 PCB。

- **#87②⑤ 已落 `3d4a0d5`（origin/main）；test V4 在线验收完成（2026-11-16），未发布**：087E `sch.readback`
  可选 value/mpn 与来源已实现，P43 三器件与公开 ATTR 双源一致、11 netflag 为 null；087F1/F2
  PCB viewport、`capabilities.pcbRenderViewport` 与 liveevidence 已接入，旧 connector 缺 flag
  零 render。主代理 F1 **74 passed**、F2 Python **242 passed**、connector **809 passed**，
  独立变异均先红后恢复；直接 render 两板目检、SVG 具名拒绝；`review-evidence` exit0/
  capture.ok=true，`pcbImage.status=ok` 三板、livePcb ok、P43 焦点恢复，delivery 仅
  datasheets=unavailable。V3/生产非空板未覆盖，#87 待提出人复验不关单。任务书
  `tasks/087e_readback_value_mpn.md`、`tasks/087f1_pcb_viewport_render.md`、
  `tasks/087f2_pcb_evidence_integration.md`、`tasks/087f3_pcb_visual_docs_live.md`。

- **038Z2–Z4 真实 eprj3 兼容核查（2026-11-16，EDA 4.1.100）**：真实目录
  `E:/LC Project/test V4` 的 3 个 `.epcb2` 与 7 个 `.esch2` 只读合流；离线/在线均 exit 1、
  schema7，三板字段完全相同，60 条 findings 多重集一致，archivePcb ok/errors 一致。
  真实多文件正路径成立，但三块文件没有库副本，重复 PCB/分歧库/相同库三种 guard 未在真实文件
  上触发；17 个合成测试仅补充，不冒充真实负例。7 页 2603 条 `yAxisDirection` 全为 up，
  NO_CONNECT=0，SCH_PAGE 本体内缺省标记的坐标记录=0；NC 与缺省路径仍未覆盖。逐板
  components 全为 0，真实非空多板仍未覆盖。证据 `outputs/review/038z2/differential.json`、
  `038z3/record-scan.json`、`038z4/board-scan.json`。

- **038Y5O V3 `test` 在线 gate（2026-11-16）**：宿主实测仍为 4.1.100，PCB1/2 各严格
  DRC errors=1 / items=1 / truncated=false，gate RED / exit 2，checkup 均未运行；Start Page
  已恢复。只完成 `.eprj2` 路径验证，不是 3.2.x 宿主验收，也没有 GREEN。后续需清洁授权
  测试板与 V3 宿主环境。证据 `outputs/review/038y5o/`。

- **天然 GREEN 与 V3 环境裁定（岳，2026-11-16）**：没有满足当前严格审查规则的天然
  GREEN PCB，成熟产品也可能存在若干问题；天然 GREEN 不再列为本机必做，不为凑通过放宽规则。
  GREEN 正向编排继续由既有 fake/合成测试支撑，真实 RED/INCOMPLETE 如实保留。身边设备均为
  V4。自 2026-12-01 的 0.6.5 正式口径起，V3（3.2.x）宿主停止支持，不再等待外部验收、
  不再安排适配或缺陷修复；`.epro2` / `.eprj2` 是容器格式而非宿主版本，legacy 离线读取、
  解析器与既有夹具继续保留，历史“未验”记录不改写。


- **550 离线 PCB 铜路径（已实现并完成本批验收）**：`boardwise pcb net-path FILE --from REF.PAD --to REF.PAD [--board]` 只读 `.epro2/.eprj3`，输出 `boardwise.pcbNetPath/1`，三态 CONNECTED/NOT_PROVEN/INDETERMINATE；只用 pad/直线 track/via，pour/PLANE 排除，ARC、未知几何、netless 铜与 via-in-pad 不制造证据，多板必须选板。核心与 CLI 最终聚焦 **371 passed**、卫生 **4 passed**，真实归档三种判定和两组主代理变异均核过；未跑全量。任务书 `tasks/550_pcb_net_path.md`，公开说明 `docs/review-sop.md` §3.2。在线、ARC 建模、through/layer、真实非空多板与 via-in-pad 宿主语义仍未覆盖。550A P1 已完成原始 ARC 数据与同网降级，最终组合 **726 passed / 1 skipped**；角度单位仍未证实，P3 几何禁止，ROBOT 不转绿。P2 与静态在线探针已做，test/ROBOT 均 active=null，未强行切页。551 `pcb.net_class.list` 已完成 connector/protocol/docs 离线实现：Connector **821 passed**、Python 邻域 **339 passed**，读不到为 null 不伪造空类，非 PCB 焦点拒绝；ROBOT 真实调用已完成：classes=[] 且 netRules=49，双 reads 成功、规则集前后逐字不变，Start Page 已恢复，daemon/connector 0.6.2 保留；非空网络类仍未覆盖。ARC 宿主角度已证实为度，但几何 bbox 不能判定扫向，P3 继续禁止。任务书 `tasks/551_pcb_net_class_list.md`。sch replace/rebind 与 PCB 同步各自独立成批，不在本批夹带。

- **550B 在线只读实例探针（已本地提交 `9f73ede`，未推送；2026-11-18 真机验收完成）**：`sys.probe {instances:[…]}` 以封闭 kind/method 调用既有 PCB 图元，严格 PCB 页守卫，只回 ID；line/arc/via 的 entireTrack/adjacent 均实测可用，includeVias=true 确实多返回 via。基类 pad 无 getConnectedPrimitives，有界 ComponentPad 回退实测 55 组件唯一匹配、零读错误，true/false 各返回 2 条走线。Connector 全量 **846 passed** + typecheck，Python 合同/政策 **113 passed**；主代理两组独立变异先红后恢复。V3 未验，不宣称 live net-path。任务书 `tasks/550b_live_primitive_probe.md`，本机证据 `.tmp_550_live/`。

- **552/553/554 多单元与跨板位号误报修复（已本地提交 `14e8f39`，未推送；2026-11-19 完成）**：多单元按 PIN.partId 拆引脚，并以相同非空 Unique ID/Device + 不同 partId 认定同一物理件；同引脚冲突、缺身份与复制件仍报重号。跨板同名保留项目事实但不再产生 ERROR，同板同页/跨页重号不变。宿主网表 4 件 / 32 脚的完整成员集合全部对拍一致；DSH 实际 CLI 同一归档复跑为 0 ERROR、0 条位号 finding。A/B 派生基线 80+188 passed，最终综合 552 passed，合同/卫生另 127 passed；主代理两组独立变异均先红后 cp+SHA 恢复。未跑全量；综合命令另见 4 条绘制线 CLI 合同漂移，layer 另有 1 条其他线跨层红，未越线处理。任务书 `tasks/552_multi_unit_designators.md`、`tasks/553_cross_board_designators.md`、`tasks/554_designator_integration.md`，证据 `evidence/552/`、`evidence/553/`、`evidence/554/`。

- **555 批量手册链 live/DSH 集成（已本地提交 `14e8f39`，未推送；真实试点 2026-11-19 完成）**：`parts hunt --live` 复用全身份阶梯，`--from-report` 只处理 needs_datasheet；跨板同位号按真实身份分别寻址，候选 sidecar 加身份后缀防覆盖。DSH 新增 `boardwise_parts_hunt`，支持 answers/claims 和显式 shelf，不重写下载器。真实报告展开为 18 个身份行；4 份 claims 过生产闸、0 拒绝，3 颗转机器核验待签，1 颗原已 verified。真缺资料 20→17、机器待签 0→3，needs_datasheet 仍 15、verdict 仍 incomplete。Python **218 passed**、DSH **207 passed / 1 skipped**，真实适配层零外呼冒烟通过，主代理两组变异先红后恢复。全局货架与真实设计未写，临时 daemon 已收。插件包 `.tmp_555/boardwise-dsh-0.6.3-beta.3.tgz` 未部署；CLI 合同快照已由 556 生成并同步（559 新增命令的合同由 560 再核）。U8 身份、EST026 图像文字层、机械件与无脚表连接器仍需人工。任务书与证据 `tasks/555_datasheet_hunt_integration.md`、`evidence/555/`。

- **556 shared CLI 合同与 `_page_y` 跨层集成（审查/shared 归属已随 0ac8973 本地提交，未推送）**：`parsers.schematic.page_y` 公有化并保留 `_page_y` 兼容别名，`engines/v4facts.py` 只消费公有入口；`tools/cli_contract.py --write` 从真实 parser 一次生成，hunt/draw/bridge 三类既有漂移同批收口。主代理两组独立变异先红后 cp+SHA 恢复：v4facts 回退私有 `_page_y` → **1 failed / 8 passed**（`test_no_private_name_crosses_a_layer`），去掉 `page_y` 负号 → **4 failed / 37 passed**（v4facts 与 agentadjusted/CLI 坐标断言同时翻转），恢复后 **50 passed in 15.23s**。证据 `evidence/556/`，任务书 `tasks/556_shared_cli_layer_integration.md`。

- **557 审查线台账提交状态校正（审查/shared 归属已随 0ac8973 本地提交，未推送）**：只改文档，按真实归属写 550B=`9f73ede`、552–555=`14e8f39`、087E/F=`3d4a0d5`（`origin/main`），均**未推送**；文档/工作区聚焦 **67 passed**。558 开始时那两条 `owner` 红来自他批新增 `src/boardwise/core/connection.py` 未登记（157→159），与本批无关，559 已最小同步。任务书 `tasks/557_review_ledger_status.md`。

- **558/558B 手册义务分类（审查/shared 归属已随 0ac8973 本地提交，未推送）**：新增四类义务 `ic-facts` / `connector-pinout` / `identity-unresolved` / `no-ic-facts`，机械件走 `ok:null + applicable:false` 三通道、不查本地 PDF、问题指向 `parts accept-unknown --reason`，连接器查询改 `pinout/引脚定义/脚位图`；机械 marked 行仍收集 seed，过滤只在 facts 触发输出循环。真实重算（同一 `.epro2` + `.tmp_555` parts-v2 只读）：unreviewed **23→23**、needs_datasheet **15→11**、义务分布 no-ic-facts 8 / connector-pinout 6 / ic-facts 9、verdict 仍 `incomplete`、`factsTrust` 三份 `machine_verified` 不变。父验聚焦 **135 passed in 19.03s**，变异 A（禁机械分支）**4 failed**、变异 B（禁连接器分支）**2 failed**，恢复 SHA `2e2b228f…`。558B 由 `partkind` 精确族词把 EST026 三行转为 `connector-pinout`，父移除该词 **3 failed**、恢复后聚焦 **68 passed**。**三份机器档已由岳签核为 verified；U8 身份只体现为 `pinoutSource: "none"`，未伪造行内身份结论；机械件退出 hunt 工作清单不等于审查通过。** 证据 `evidence/558/`，任务书 `tasks/558_datasheet_obligations.md`、`tasks/558b_est026_part_kind.md`。

- **559 在线 PCB 连通证据（审查/shared 归属已随 0ac8973 本地提交，未推送）**：纯函数投影 `core.connection.project_connection`（schema `boardwise.pcbConnection/1`，无 `path`/`hopCount`/`viaCount`）+ `boardwise pcb connection --from REF.PAD --to REF.PAD`（仅在线，退出码 0/2/3）+ connector `pcb.connection_probe` 只读 action（`risk=read`、`design_write=False`、`params=(from,to)`）。父验 **268 passed in 29.66s** Python、connector typecheck + **43 passed / 0 failed**；两有效变异先红后 cp+SHA 恢复（类型闸 **2 failed**、缺口闸 **9 failed**）。真实**预验**：用已激活的 550B `sys.probe` + 同会话归档身份，正例 CONNECTED、负例 NOT_PROVEN，与离线 550 判定一致——这是**预验，不是新 action 的激活**。原生 `pcb.connection_probe` 在旧 daemon 上 **exit 3、stdout 空、`unknown action 'pcb.connection_probe'`**，当时未热更、未部署、未发布（此失败史保留）。**2026-11-20 原生激活成立**：经用户另行授权，daemon 重启 + connector 写入 + 用户完整重启 EDA 后，`sys.connector_status` 新实例 `inst-015644463-2wuenu0j`（`bootstrapAt`/`activateAt`=2026-11-20T01:56:44.463/465Z），首次激活成立；正例 `LED1.2→U10.2` exit0 `CONNECTED`、唯一 `direct-shared-track` `2988899bbc9547de`，反例 `C22.1→C23.2` exit2 `NOT_PROVEN`、`proof=[]`，unknown/errors 均 0，与离线 550 一致，焦点恢复、`designWrites=0`；权威证据 `evidence/559/native-activation-success.json`。菜单点击只增 `evaluations` 不改 `bootstrapAt`、必须完整重启这一条也一并留档。证据 `evidence/559/`，任务书 `tasks/559_live_pcb_connection.md`。
- **559B 在线连通收窄为 direct-only（审查/shared 归属已随 0ac8973 本地提交，未推送）**：真实板上取一个离线 550 分成 **6 个分离铜分量**的网，`getEntireTrack(true)` 返回 **76 个 ID 且 truncated=true**，其中四个 ID 来自其他分离分量（`evidence/559/entire-track-rejection.json`）⇒ **成员资格不能证明物理连通**。proof 只剩 `direct-shared-track`（两端 direct 同一有类型 Line/Arc）与 `direct-other-pad`（一端 direct 明确是对方焊盘）；connector 不再调 `getEntireTrack`，响应无 `tracks[]`、无总 ID 预算与 `coverage.ids`；legacy 非空 `tracks[]` 在 Python 侧记 `entire-track-unsupported` unknown，永不用于正证明，也压住否定。`NOT_PROVEN` 重定为「direct 范围内两端无共享图元」，**不是开路**；多跳铜需另立 `getAdjacentPrimitives` 图合同（激活成立后仍不越此界）。P2 三项披露修复保留（`direct-non-proof-type` / refusal 文案与 stdout 分离 / `versions.missing·error`）。新反例：from direct=t1、to direct=t2、from.tracks 含 t2 **不得 CONNECTED**；无 tracks 且完整无交集才 `NOT_PROVEN`；Connector happy path 断言 entireTrack 调用为零。`contracts/cli/v1.json` 官方重生成。任务书 `tasks/559b_direct_only_connection.md`。

- **560 目标 1/2/4/5 总集成与文档收尾（审查/shared 归属已随 0ac8973 本地提交，未推送）**：#87 的 087E/F 状态改「已落 `3d4a0d5`（`origin/main`）、未发布」，550B 行尾只留「未推送、未发布」，555 行末合同状态改「556 已同步」，protocol/connector 的 last-dot 说明改为「designator 可含点」、protocol `returns` 的 `direct` 示例删除 TS 无有的 `status` 键；556–560 实况入账本文件与 TASKMAP。DSH **不新增 connection 工具**：typed CLI 底座先验收，原生 action 激活需另获授权后再裁是否适配；本批只核既有 DSH 全套不回归，不 bump、不 pack。本批不推送、不部署 DSH、不发布；**最终验收（第三轮全量）11 failed / 11921 passed / 26 skipped / 2 xfailed in 2593.86s**：二轮 9 处审查/shared 红（537A 2 / 540 4 / 038 3）全部消失，剩余 **11 处全部落在绘制线**（`test_116_ordinal_consumption` 1、548m 1、543h2 1、548c7 4、548d_wifi_ground 1、543h3b 1、draw_plain_carrier 1、548k_stub_lane 1），按绘制线归属披露；**不写全仓全绿，也不安排第四次全量**。connector 864 passed + typecheck、DSH 207 passed/1 skipped + typecheck/build、Rust 177 passed/4 ignored 为各线读数；合同父变异移除 connection_probe 例外 2 红、owner 回退 4 红、038 旧 hash 回退 3 红，cp 恢复后 119 passed。native action 激活已于 2026-11-20 另行成立（`evidence/559/native-activation-success.json`，direct-only 范围不变、不声称板卡 GREEN）、三份机器档已由岳签核为 verified、U8/EST026 身份未伪造。

- **561 DSH `boardwise_pcb_connection`（工作树完成、未提交未推送）**：在 parts hunt 后、draw 前注册第 14 个工具，参数 `from`/`to` 必填，`project`/`instance`/`port` 可选；只构造 `pcb connection` argv 并复用 `TEXT_OUTPUT + executeCli`，不在 TS 重判 direct/verdict。DSH **218 passed / 1 skipped** + typecheck/build，文档/同步 **58 passed**；父变异撤注册 **13 failed / 12 passed**、argv 换端 **4 failed / 7 passed**，均 cp+SHA 恢复并复绿。未部署、未 pack、未发布；多跳邻接图另立 562。任务书 `tasks/561_dsh_pcb_connection.md`，证据 `evidence/561/`。

- **562 在线多跳 PCB 铜路径图合同（规划，合同已写、实现未开工）**：独立 `pcb.path_probe` / `pcb path` / `boardwise.pcbLivePath/1`，不改 559 direct-only；Connector 只收集证据，Python 以确定性 BFS 返回逐跳路径。首批中间邻接必须双向互证，单向、缺类型/net、截断与预算耗尽均压否定；`getEntireTrack` 永远不作 proof。Arc、Pad↔Via 未获真实语义前不支持。后续拆 562A Connector、562B Python/CLI、562C 真机/DSH，任务书 `tasks/562_live_pcb_path_graph.md`。

- **562A/B 在线多跳路径实现（工作树完成、未提交未推送）**：Connector `pcb.path_probe` 只回图证据，主代理三文件 **52 passed**；Python `core/livepath.py` 以双向邻接和确定性 BFS 输出 `boardwise.pcbLivePath/1`，`pcb path`、protocol、owners=161 与 `--json` 原子写入已接通，十三文件 **376 passed**、Connector **876 passed**。父变异覆盖 Arc/预算、单向/截断、错 action/JSON 写失败，均先红后 cp+SHA 恢复。562C 只做真机激活与同会话对拍，DSH 适配不做；任务书 `tasks/562a_connector_path_probe.md`、`562b1_live_path_projection.md`、`562b2_live_path_cli.md`、`562c_live_path_live_acceptance.md`。

- **562D 多跳对抗审查三处小修（工作树完成、未提交未推送）**：两遍扫描消除 `Pad` 端点伪 non-reciprocal；`calls > cap` 才额外判计数截断；JSON 写入覆盖 `OSError + ValueError`。主代理 **85 passed**，恢复单遍与 `>= cap` 两项变异均先红后 cp+SHA 恢复。跨层只留 562C 真机探针，未新增生产规则；证据 `evidence/562c/adversarial-review.md`、`evidence/562d/`。

- **562C 在线多跳真机验收完成（2026-11-21，工作树未提交未推送）**：新实例 `inst-001605508-glojp393` 激活后，direct CONNECTED、多 Line＋Via CONNECTED（8 hops/1 via、内部图元与离线一致）、分离负例 NOT_PROVEN、U5.2 Pad↔Via 为 INDETERMINATE；20 组跨层候选直接边均为 0，Arc 未启用。非 PCB 焦点拒绝、原 P1 恢复、设计写零，开发态 daemon 已停止。最终 Python **35 failed / 11997 passed / 26 skipped / 2 xfailed / 3 errors**，差分仅移除 shared owner 计数红、added=[]，其余归绘制线；Connector 876、DSH 218/1、Rust 177/4 ignored 通过。DSH 适配明确不做，证据 `evidence/562c/live-acceptance.md`。


- **563 共享网表与可回验电路语义（2026-11-24，聚焦验收完成）**：绘制线薄 Netlist 读取器已下移 `core/netlist.py`，candidate 与 drawlint 共用；`PinRef` 以 source_id+pin_key 保留同名实例与同号脚，不带身份的查询拒绝歧义。`core/circuitsemantics.py` 输出 `boardwise.circuitSemantics/1`、类 C 文本与整体回验；只派生 two_pin/parallel/series，series 包含端网，闭环、重复位号和 unproven 不猜连接。最终聚焦 **246 passed**；主代理四项变异分别 **5/1/5/1 failed** 后 cp+SHA 恢复。`f508328` 已含主体，最终闭环修复、563 测试与文档仍在工作树，未提交、未推送。任务书 `tasks/563_netlist_semantics.md`，公开合同 `docs/circuit-semantics.md`。无新 CLI/DSH/真机/全量，器件功能语义、CBB 内部与跨板不在本批。


- **2026-12-01 审查线续批（工作树，未提交未推送）**：
  - **V3 宿主停止支持声明**：两份同步 SKILL 与 `docs/v3-v4-boundary.md` 已明确 0.6.5 正式口径起
    V3（3.2.x）宿主停止支持，V4 为唯一宿主目标；`.epro2` / `.eprj2` legacy 离线读取不砍。
    文档钉 **60 passed**；父级两处变异（容器保留句、V4 目标表头）均先红后 cp+SHA 恢复。
    connector 范围、parser、CLI 与历史夹具未改。
  - **621E6 golden 直读**：`tools.differential_compare --golden` 可直接以 case book 复核 Rust
    17 case，旧 Python↔Rust 链不变，两侧 Rust 规范化 SHA-256 相同。父级聚焦 **289 passed**、
    真实 17 case 两链 `ok=true`，两项变异恢复。任务书 `tasks/621e6_golden_direct.md`。
    这只是 R1 前置，**未批准、未执行任何 Python 删除**。
  - **562E DSH 多跳路径**：新增 `boardwise_pcb_path`，只构造 `pcb path` argv，180 s 初版预算、
    text transport、exit 0/2/3 原样；DSH **243 passed / 1 skipped** + typecheck/build，Python 同步/文档
    **65 passed**，父级预算与 argv 变异恢复。任务书 `tasks/562e_dsh_pcb_path.md`。
  - **697 双端实例寻址**：`review-net` / `draw explain` 新增 `--from-source-id` / `--to-source-id`，
    旧 `--source-id` 不变，新旧不混用；DSH 同步薄参数。父级 Python **166 passed**、恢复后 652 **65 passed**，
    DSH **243 passed / 1 skipped** + build；两项变异恢复。任务书 `tasks/697_net_query_endpoint_identity.md`。
  - 后续 563C 器件 kind、698 显式选板、699A/B 挖洞修复另按各自任务书串行验收；此处不提前记完成。


- **563C/699A/699B 已验收（2026-12-01，工作树）**：563C 增加独立 `boardwise.partKindProjection/1`
  与两 CLI `--part` 的 `partKind`，复用 partkind，不改 circuitSemantics/1；同 designator+source_id
  重复实例与显式货架失效两项已返修，父级聚焦 **218 passed**、恢复后 **81 passed**，两项变异恢复。
  699A 让 golden `--output` create-new-only，最终写失败两模式均 exit 2 且无 stdout/traceback；
  聚焦 **295 passed**、恢复后 **49 passed**，独占写与 OSError 变异恢复。699B 给两个 DSH PCB 工具补
  前导 `-` 输入拒绝，多跳预算升 **240 s**；DSH **245 passed / 1 skipped** + typecheck/build，
  恢复后两 spec **26 passed**，direct 闸与预算变异恢复。三者均未提交、未部署、未做新真机。
  任务书 `tasks/563c_part_kind_semantics.md`、`699a_differential_output_honesty.md`、
  `699b_pcb_tool_input_guards.md`。698 选板查询仍按自身任务书验收，不提前记完成。


- **698 多板显式选板查询已验收（2026-12-01，工作树）**：`core.netlist.project_netlist_view`
  统一两命令的选板逻辑，只按 BOARD uuid 逐字匹配；未给 flag 的单板输出不变，多板仍拒绝。
  真实 MOTOR 的 `d4e25055678bdfd7`（控制板）与 `6e067d9e017e2d90`（驱动板）分别查询，
  GND/MOTA 成员不串板；两 CLI JSON 一致，DSH `board` 参数对空白/前后留白执行前拒绝，不裁剪身份。
  Python **488 passed**、恢复后 698 **30 passed**；DSH **245 passed / 1 skipped** + typecheck/build，
  net-queries **12 passed**。title 代 uuid、重复 uuid first-wins、DSH 留白三项父级变异均先红后恢复。
  任务书 `tasks/698_board_net_query.md`。未做 CBB 内部、`--interconnect` 或跨板声明边第二派生。


- **本轮集成复核（2026-12-01）**：在 698 与全部返修恢复后，connector **936 passed** + typecheck，
  DSH **245 passed / 1 skipped** + typecheck/build，Rust **392 passed / 4 ignored**（fmt、Clippy 通过）。
  `test_565f_cli_contract + dsh_plugin_sync + repo_hygiene` **28 passed**，文档与卫生另 **64 passed**。
  本轮按小批纪律未重复跑 Python 全量；0.6.5 预览版既有全量读数不冒充本轮 mixed-tree 全量。


- **函数层对抗挖洞结论（2026-12-01）**：697/563C/698 只读复核与 4 个临时探针，**未发现可复现
  行为缺陷**。同 designator+source_id 歧义、raw/model 差异、显式货架信任闸、选板身份、flag 组合、
  DSH/CLI 一致性、exit/board 字段与 partKind 误导面均已对抗。空工程的 non-addressable 文案与非法
  `DesignModel` 塞入 `ProjectModel.boards` 的健壮性样本按现有合同判为非本批缺陷，不扩修。
