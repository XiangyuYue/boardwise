# 排期（2026-12-23 更新；主代理维护，岳裁）

## 发版规矩

发版规矩不变：挖洞 swarm + 上机 + 实测三闸全过才发；**正式版一周最多一发、何时发由岳定**，其余一律按**内测（prerelease）**发；同一天只发一版；daemon 与 connector 只要求 major.minor 系列同步、补丁号独立，系列升级时两边必须同升；**dsh 插件从 0.6.0 起与 boardwise 外部版本同号**（`0.1.x` 到 `0.1.3` 止；插件改动用固定 commit 复检到达，不为此挪 tag）。

| 版本 | 内容 | 状态 | 依赖 |
|---|---|---|---|
| **v0.5.14**（内测）✅ 10-17 已发 | main 已落：187c / 188A / 188B / 189A1 / 189A2 / 189B / 189C / 189Cf / 190；+ **190S** 底层丝印真机定标（含 editor_pose 上机对拍） | 190S 开工（10-17） | test 窗口在线 |
| **v0.5.15**（**正式版**，岳 10-17 裁）✅ 10-17 已发 | **515B** 保密闸/dsh/文档 12 洞（pre-push 解析失败拒推、hygiene 读不到文件 exit 1、zlib 假头吞流、`-n +8` 绕过、钩子可执行位、dsh 截断标注…）· **516** 岳审查反馈：A1 同电位豁免按绝对电压判、A2 载流按连通分量展开、A3 needs-datasheet 侧车自动并入 + B1/B2 + C1-C5 · R4 实验④结论记档（菜单点击免重载激活成立）· **201C 布线协商踢出本版** | 三闸全过：挖洞✓（23 洞→12 修复）· 实测✓（6242 passed / 0 failed）· 上机✓（双窗热更 verified、在线离线 47/47 对拍、draw lint 0 error） | — |
| **v0.5.16**（**内测**，岳 10-18 裁） | **审查线资料获取（R6）三连**：**520** `parts hunt` 批量寻址（C 号 → 立创 detail API → `pdfUrl` → 下载 → 带页码 `.txt`；46 颗板 24 个唯一 C 号冷启 41 s、热缓存 1.2 s / 0 外呼；`--offline` 零外呼出工单；只发 C 号，`hunt-audit.jsonl` 逐条留证）· **521** `--apply-facts` 收 AI 读 txt 的产出（六道闸，最硬一条**引文逐字**；改一个字 → `no candidates/` 目录）· **522** `facts_verified` 布尔 → `facts_trust` 三档（`candidate` / `machine_verified` / `verified`；**判据=结论 vs 数字**，十一条算数字的规则吃机器核验、结论类仍要人工；每条 finding 统一带「未人工确认」；verdict 不涂绿）· 附带：`docs/drawing-algorithm-brief.md`（绘图困境/证伪路子/接口，给外部算法推演用） | 三闸：挖洞（522 自审出 2 处回归并修）· 实测见下 · 上机待做 | 真机 daemon 需重启以载入 0.5.16 |
| **v0.5.17**（**内测**，岳 10-18 裁：修完再做真机核验） | **v0.5.16 挖洞补做**（5 缝只读 swarm，46b9c1f..ea6b1ce）→ 12 条高严重级缺陷全修：**521 的引文闸**（纯子串 → 10 字符/3 token 下限 + 两端词边界；`pin_appears` → `pin_appears_in_evidence`，pin 必须印在这条 claim 引的那几行里，一并钉死「引文与事实不绑定」）· **522 的两条绕过**（`OpenDrainPullup`/`UsbCcPulldown` 直接读 `entry.facts`，现在走 `FactsRule.admissible`；四处裸读 `entry.category` 改走 `shelf_declaration`）· **保密审计**（新增 `dest` 记目标 host、审计每次运行清空、`--apply` 只收 http(s)）· **假话与崩溃**（`--offline` 报告不再说「都拿到了」、`facts_trust: null` 报错、`--shelf` 继承 uuid/params、无身份件不再 `IdentityLeak` 崩、`quotes: 5` 不再 TypeError、`.txt` 无页码改判 `no-document`）。新回归 6 条 | 三闸：挖洞✓（12 修）· 实测见下 · 上机待做 | v0.5.16 的 release notes 已标「请用 0.5.17」 |
| **v0.5.18**（**内测**，2026-10-19 立） | **527 收口批**（0.6.0 之前必须落地的尾巴，任务书 `tasks/527_pre060_loose_ends.md`）：**527A** `IntentSource` 转发 `rails`/`signals`/`buses`（按文档构造的合成上下文里合同曾被静默读成空）· **527B** connector `readback` 页型守卫（B4：焦点不在 PCB 页时 `TypeError`）+ 信封文档（B3）· **527C** 189A2 跨视图 7/8/6/2 条分类与裁定 · **527D** `parts classify` + `category_trust`（523：机器核验的件终于有分类授予路径）· **527E** 文档收口（189A1 结案不改、088b DRAFT 归档） | **✅ 2026-10-19 已发**（内测，tag `v0.5.18`）：挖洞两条缝 16 洞 / 14 修 2 记 · 全量 6472 passed / 25 skipped / 0 failed · connector 532 + tsc · dsh 50/1 + build · 上机 3 窗 connector 0.5.18 verified（B4 正/反例 + 对照组）；产物 exe `8e547a0b…` / eext `48abe3b5…` / dsh `e84862c1…` | — |
| **v0.5.19**（内测，未排） | **R4-C（岳 10-19 裁）**：`bridge update-connector --no-reload`（写记录、不 reload，点一次扩展菜单生效，**528A 已落工作树**，含 528A-a 版本闸：显式 `--version` 与 `extension.json` 不一致直接 exit 2，避免一次必然假 FAILED 把人赶去卸载重装）；**stub 方案冻结到 0.6.x 之后**（实验④已证明「写 + 点一次菜单」可用，stub 只剩「零点击」的增量，却要换来无认证 WS 上执行远端载荷的风险）。真机已验：`--no-reload` exit 0、instance id 前后不变、无 `--yes` 也不问确认（`outputs/528a/evidence.md`） | **✅ 2026-10-20 已发（内测，tag `v0.5.19`）**：+ **527D2** `category_provenance` 落货架 · **527D3** 17 个分类读点分档感知（`category_verdict` 三态）· **201F** A\* 可采纳下界（A\* 14.2 s→2.05 s，83 预览逐字节相同）· **四条缝的只读红队 21 洞 / 20 修**（含 3 条比改动前更糟的真回归）。读数：pytest 6621 passed / 25 skipped · connector 536 + tsc · dsh 50/1 + build。产物 exe `4a2fda98…` / eext `4f672ec7…` / dsh `e84862c1…` | — |
| **v0.5.20**（**内测**，2026-10-23） | **审查线实板反馈修复**：#83 铺铜包含性判据恒真（间距静默丢行）· #84 载流不建模铺铜/分支（承担铜时细线档降 UNKNOWN(INFO) 逐段点名）· #85 同封装焊盘对误报间距 · #86 旧库 Value 为空按货架 MPN/C 号补容值；**#88 以 5 条 `xfail(strict=True)` 记档**（铺铜弧当弦视图）· **绘图线并回 main**（merge `534d21f`：520a2–533 多岛落图）+ **535 合并暴露三层回归修复**（`2c71844`：pin-text 单模块容忍、地网降级旗标+记账、埋脚逃逸）+ **535 跟进**（`f4f3709`：143 F1 拒绝保持在 gnd 降级之前）· dsh 迁移（`docs/handoff.md`、SKILL 双副本、根 package.json shim `23b2a53`）；dsh-plugin 0.1.3 | 挖洞✓（dsh 子代理只读红队：0 实锤 / 4 存疑记档）· 实测：dsh 侧 6934 passed / **5 环境红**（3 条钩=沙箱拦 msys BaseNamedObjects、1 条 hunt=假接缝+真网络、1 条=并行竞态单跑即绿，机制均定位记档）——**0 红读数待在非沙箱终端补取**（`--basetemp=$env:TEMP\tmp_pt_rel520`）· connector 536 passed + tsc · dsh 50/1 + build；产物 exe `b0e0dce9…` / eext `E523BD6F…` / dsh `16DA3308…` | — |
| **v0.5.21**（**正式版**，2026-10-23） | **dsh 迁移暴露的测试基建三修**（发布 v0.5.20 时被沙箱环境照出的暗伤）：① `parts hunt` 的 fetch_detail 假接缝修复（`cli.py` 函数内局部 import 甩开猴子补丁 → `globals().get` 优先 + 惰性兜底；`test_520_parts_hunt` 离线密封，521/522 两处同名死补丁一并激活）· ② 钩测试 3 条加 sh 共享对象探测 skip（本机 python 子进程受限时自动 skip，非受限环境照真跑）· ③ guard probe 收集竞态根治（`--confcutdir=tests/`，churn 对拍 5/40→0/40）· 附带：epru docstring 抹除机器路径、handoff「在 dsh 里跑测试」基线节 | 挖洞✓（dsh 红队 0 实锤）· 实测✓（**dsh 与终端双边 6936 passed / 0 failed / 25 skipped / 5 xfailed 逐字一致**，互证等价；钩链另有真实 commit/push 触发旁证）· 上机：无新增 bridge/connector 行为面，闸不适用；产物 exe `93a4be1d…` / eext `55FABAA6…` / dsh `16DA3308…`（0.1.3 未变） | — |
| **v0.6.0**（正式版，2026-10-31） | 200A/B/C 报告与高速审查 + 542 反激人工锚 + CH343 示例 + 527D2/D3 + 540 平台准备 + V4 单 PCB 首批 + #89 同网测量与证据披露 | 全量 **8821 passed / 25 skipped / 0 failed**；connector 542、DSH 127/1、Rust 47+显式4；真机 doctor 9/9、evidence exit 0、P4 lint 0/0/0；三件发布件验收通过 | — |
| **v0.6.1**（**正式版**，2026-11-10 发布；工作树定稿 2026-11-06） | V4 多 PCB 与记录一致性 + 041 跨板声明 + 焊盘/货架/去耦/跨视图修复 + 541 R1/R2/R4 opt-in 闸；CH343 成对布局与持久化 + CH340 第二拓扑；DSH 安装与输出加固；**549 首次配对显式授权** | **已正式发布**：main `47713c2`/`8ad625e`/`9ffeb3b`，tag 与 Release `targetCommitish` 均为 `9ffeb3b`（`prerelease=false`、latest）；发布快照 Python 10628 passed / 39 skipped / 1 xfailed（另两条已登记 115/116 的 098 基线差异、0 errors，不称全量全绿）、Connector 608 + typecheck、DSH 137/1 + build、Rust 111/4 ignored；三件附件回读逐字节比对一致；真机边界以本版 Release 记录为准，不把 partial 写成板级通过 | 真实非空多板＋库、4.1.94+ 探针、541 R3/I/R4 桌面部署（隔离实载已验）与 CH340 重开验证仍开放 |
| **v0.6.2**（**正式版**，2026-11-17 发布） | 离线铜路径、真实网络类、V4/PCB 证据、声明式服务支路与布局修复 | Python 11677 passed / 24 skipped / 2 xfailed；Connector 821；DSH 169/1；Rust 177/4 ignored；三件附件已发布 | ARC 几何、非空网络类、V3、真实非空多板与任意自动整页仍开放 |
| **v0.6.3**（**正式版**，2026-11-22 发布） | 在线 direct/多跳铜路径、多单元与跨板位号、手册链、保存候选预检、零候选恢复与页面/局部调整守卫 | 发布前挖洞修复 page lock 二次偏移与 path daemon 提前超时；三件套统一 0.6.3，Connector 893、DSH 218/1、Rust 177/4 ignored；全量、真机、发布件与哈希以本版 Release 为准 | Arc/Pad↔Via、V3、真实非空多板、多跳 DSH 与任意自动整页不承诺 |
| **v0.6.4**（正式版，2026-11-28 发布，tag `6d2e88e`） | Rust 审查计算内核随附发布件并默认启用（不支持时回退 Python） | 已正式发布（`prerelease=false`） | — |
| **v0.6.5**（正式版，2026-11-30 发布，tag `0364dbe`） | V4 为唯一在线宿主目标、`draw preflight` 图幅证据链、离线 `draw move-propose` 链、跨模块铜须合岛/显式处理、官方 CLI 只读适配起步 | 已正式发布（`prerelease=false`）；离线 move 首版仅普通器件 v1 平移 | — |
| **v0.6.6**（正式版，2026-12-08 发布，tag `5bfeddb`） | 多 group archipelago 合页与 part-first 阅读链、内部封闭 `lcedaapply` 写传输与六缝审计加固 | 已正式发布（`prerelease=false`）；多组能力限合成场景 | — |
| **v0.6.7**（正式版，2026-12-14 发布，tag `5c572a4`） | 接入立创官方 CLI、大工程审查进度跟踪与断点恢复、加强原理图布线校验、支持 DeepSeek Harness 0.3 | 已正式发布（`prerelease=false`）；Connector 0.6.4 无需重装 | — |
| **v0.6.8**（正式版，2026-12-22 发布，tag `8ed670f`） | 供电路径/保护/反向回供与工作条件审查、首页优先风险、原生保真读取与跨页身份隔离、离线布局编辑/回放与绘制编译约束 | 已正式发布（`prerelease=false`，当前 Latest）；L2 + 三组件验收，18 个 L2 失败核实为基线既有、未跑 L3；见 `docs/releases/v0.6.8.md` | — |
| **v0.6.9-rc.1**（预发布，2026-12-23 发布） | 0.6.9 首轮预发布（tag 指向 `9f2c3ca`） | 已发布（`prerelease=true`，非 Latest）；见 `docs/releases/v0.6.9-rc.1.md` | — |
| **v0.6.9-rc.2**（预发布，2026-12-23 发布） | 多 PCB 未分区门控与 resume 消歧、重号按装配标志三档（保留 `net.pins` 截断）、`review finalize --dry-run`、`parts hunt --cache-only`、DSH `review_read` 分页精简、bridge 可选分页/哈希（connector 仍 `0.6.4`）、`boardEndpoints` 模型/汇总/`board-report.md` 与 resume 补算、`_rust` 同步 `0.6.9-rc.2`（`test_621d2` 51 过）、`.eprj3` 路线入 SOP、徽章 LED 标签修正与 README 图更新 | 已发布（`prerelease=true`，非 Latest；tag `dce1257`）；L2 一次过（pytest 538 passed / 1 skipped，三组件全绿），4 附件下载回读 SHA-256 三方一致；未跑 L3、L4 未通过（8/14）、光耦共地盲区与重号截断未修、`test_200a_report_integration.py` 基线 1 红已披露；见 `docs/releases/v0.6.9-rc.2.md` 与 `docs/releases/v0.6.9-rc.2-verification.md` | — |
| **v0.6.x** | **041 跨板网络**（DRAFT → 细化，040b 已落地）+ **V4 适配**（岳 2026-10-19 裁：**11 月起做**，见 `tasks/038-eprj3-tierA.md` §V4） | 0.6.0 后 | — |
| **0.6.0 后（独立方向）** | **AI 电路语义编译层**：网表 → 类型化、类 C 的可读语言，AI 读编译结果而非原始网表；调研任务 `tasks/038_v4_review_line_research.md` 只登记 V3/V4 共用语义边界，不实施编译器 | 先定义语义合同与可验证还原，再逐规则/逐视图小批接入；不与 V4 适配同批 | — |
| 远景 | **R5 SPICE**：岳 10-17 裁——等**原理图绘制过关** + **041 跨板网络**搞定后再开 | 冻结 | 两个前置 |

> **201C 处置（岳 10-17 裁 A）**：201C 布线协商**不进 v0.5.15**。150 落地页回归已实锤——
> 软预留走廊把义务网通道占住，逼 `FB_SENSE` 改走竖段，host 印的**网名行**沿竖段竖排压在 `R8` 器体上
> 0.5 单位，readability 硬拒；而 `FB_SENSE` 恰是 `core/textmetrics.py:126` 已记录的模型例外
> （`WIRE_NAME_MODEL_EXCEPTION`，15/16 吻合、它是唯一例外），readability 从未接这个例外。
> HEAD 对照：HEAD `ok=True`（1 合法候选，5 rejected 全「same geometry」）→ 201C `ok=False`（5 变体全死）。
> 改动整体 backup 在 `.tmp_201c_hold/`（router.py `3375da5b` / drawcompiler.py `221c8c9a` / 201c.patch /
> test_201c_routing.py / test_116 预算版），复活时**按 A 修**：布线后自检网名行，压器体/文本则把名字行盒
> 加进 `blocked` **单网重布一次**（201D 文本行代价的雏形），不接线例外豁免。

## 下一滚动版本（版本号与正式/内测属性待岳定）

- **版本号、正式/内测属性与发布时点**：均由岳决定，本表不预写版本号或发布日期；正式版一周最多一发、何时发由岳定（见顶部「发版规矩」）。
- **2026-12-19 阶段方向参考**：岳在 12-19 下午拍板的「单图 01 规划 → 02 绘制 → 03 独立审查串行、报告与独立验收分离、审查线嵌入各阶段」与「画出来 / 画对」职责分栏已整理入 [三阶段协作合同与阶段方向](../docs/draw-staged-collaboration-contract.md)（合同当前为本地离线回放包，未接生产调度）。下表候选批次与该方向衔接，但下一版本号仍待岳定。
- 以下只是**候选批次顺序与门槛**（方向性滚动计划，不等于开工授权）。每批开工前仍须另写六节任务书、由主代理 `swarm_task.py claim` 建任务 worktree 与白名单；同工作文件域冲突的批次串行。

| 候选顺序 | 线 / 候选批次 | 范围与当前状态锚 | 派单前置 / 依赖 |
|---|---|---|---|
| 已随 v0.6.9-rc.3 推送/预发布 · 审查 R1 | 报告披露对齐、截断分桶与基线红清理 | `unproven_nets` 中 `TRUNCATED_BY_*` 原因分桶进报告/首屏；`boardEndpoints` 补 `report.json` schema/文档说明；查明 `test_200a_report_integration.py` 中 `frontPage`/`questions` 既有键后清理该基线红（改测试期望须先经岳确认） | 单缺口文件域，经 `swarm_task.py claim`；不把 L4 未过写成通过 |
| 已随 v0.6.9-rc.3 推送/预发布 · 绘制 D1 | `.eprj3` 离线生成器产品化 | `eprj3gen.py` 已接正式 `draw eprj3` 组：`audit-page`/`sync-flags`/`grid-audit`/`snap-grid`（`--out` 只写新文件拒绝覆盖输入、`contracts/cli/v1.json` 已同步，merge `46e43ae`，L2 `release-e5667e9951` 过）；`ensure-lib`/`place-labels` 留模块层；未跑官方 `format validate` 与整工程三关 | 已完成本轮 CLI 集成锁；后续 `format validate` 或另两函数 CLI 化另开集成锁小批 |
| 三关均随 v0.6.9-rc.3 推送/预发布 · 绘制 D2 | 光耦 / P07 原生整页三关验收 | 光耦 6 件在 `b143ade` 过三关（显式声明编译 + `agent-adjusted` 修正，独立视觉 PASS）；P07 在 `/test v4` 本任务自建页 `2e2aa107ff1f4ba7` 过三关（上游显式 `mainPaths` 声明后 `automatic`、零手调、7/7 脚 Protel2 与导出核对、错网负控先红、lint 页级 `0E/0W/1I`、独立盲测 critic PASS 与 Lead 亲看 PASS，见 `docs/verification/d2-p07-native/REPORT.md`） | 已完成；过程中合入 `_rail_flag_seat` 水平出脚 S-22 通用修复（merge `55df44a`，L2 `release-374a5ed28e` 过）；本地 `test_618` 历史几何钉红 3 条待岳裁 |
| 已随 v0.6.9-rc.3 推送/预发布 · 绘制 D3 | MCU 权威脚映射只读侦察 | 已裁定 068I/717A 实际资产为 STM32G431RBT6(C431633)，`BOOT0_N` 接 `U1.12(PA0)` 为源网表脚功能冲突而非解析器 bug（`docs/verification/d3-mcu-pinmap/REPORT.md`） | 已本地合入；改接 `U1.61(PB8-BOOT0)` 还是改网名属电路设计决定，待设计者/岳确认 |
| 已随 v0.6.9-rc.3 推送/预发布 · 绘制 D4 | DSH 绘制工作流收口 | 二选一：修 `wip/dsh-draw-workflow-unfinished` 的 8 个 listener/工具顺序合同失败，或把三阶段「01 规划→02 绘制→03 独立审查」离线合同接成显式 opt-in DSH 编排 | 需岳点名范围；不接自动调度承诺，不把未合入工具写成 `main` 可用 |
| 已随 v0.6.9-rc.3 推送/预发布 · 审查 R2 | `triage` disposition 与跨版本台账 | `explained`/`accepted` 处置 + `contextHash`/设计版本变化自动重开；不动 `needs-manual` 仍 pending 硬合同 | shared 集成锁；岳先裁 `accepted` 是否进 `complete-with-open-items` 与 finalize 准入 |
| 已随 v0.6.9-rc.3 推送/预发布（并列视图）· 审查 R3 | 重号多放置实例级建模 | 采用并列事实视图 `DesignModel.placement_pin_view`（merge `e23d9d2`），不改 `net.pins` 键体系、不洗 `unproven_nets` 或 findings，避免一脚多网污染；`board_report.placementPinView` 与 Markdown 尾节已挂；L2 `release-7e25003269` 过（`1680 passed / 0 failed / 1 skipped` + 三组件） | 已本地合入；未 push、未跑 L3 全量（shared 波及评估已披露） |
| R4① 已随 rc.3 发布 / R4② 已复评但 L4 未过 · 审查 R4 | 光耦共地规则补齐与 L4 独立召回评测 | ① 已合入（规则数仍 24）；② 复评已合入（merge `4c62f51`，`docs/verification/l4-recheck-1223/REPORT.md`）：补测 13/14 执行 13/13 相符、fresh 9/9 相符，历史首封盲测仍 8/9 执行 7/8 相符；`l4Passed=false`（高风险召回/例外误报分母为 0） | ② 剩余缺口是**工程师签核的新独立高风险真值与合法例外**（非代码问题，AI 不可伪造）；L3 与后续盲测仍须岳逐项授权 |
| 待岳选定 · 审查 R5 / 发布工程 | `0.6.9` 正式版节奏与包/仓库版本 | 正式版时点（L3 须逐次批准、`test v4` 真机回归）；connector 是否 bump `0.6.5`；本地 `origin` URL 改 `XiangyuYue/boardwise`；根目录历史 untracked 残留逐项送回收站 | 逐项岳拍板；本仓 push/发布继续遵守红线与保密闸 |
| **当前第一优先 · 绘制整页突破（岳最新点名）** | 突破整页绘制（非模板换皮） | ① 旗舰靶：反激离线 V1/V2 已达 `cross=0`、`44/44`、双 NC 独立，尚差 11/11 关键实线（现 10/11）与岛旗 S-22 引线（现 17 条），达标后做 `test v4` 原生三关与盲读五要素；② 阶梯靶：极简 MCU 去耦 15s 预算已 `ok=True`（尚差电源旗 profile `gram=1`），续推 LDO/光耦旗 profile 与极简 19 件 | wave 1 离线引擎批已合入本地 `main`（未 push，L2 `release-2ec2544005` `518 passed`；详 `docs/verification/whole-page-break-wave1/INTEGRATION.md`）；wave 2 继续离线最小通用补缺，真机逐案 `test v4` 授权 + `bridge-real` 锁，禁坐标硬编码/手调冒充自动 |
| 默认不列入下一批 | 整页自动泛化重试 / 未收口历史坑 / 068Q 余项自动扩项 | P7 原生整页仍是视觉 fail 证据；700AO RC 单岛视觉未过；未获批 MCU 扫描与模板换皮整页泛化；068Q 覆盖/误报漏报余项（`tasks/review_quality_068.md`）未获点名不自动开工 | 新自动整页须岳逐案批准并带新证据；其余项与绘制任务 `allowed` 零重叠时另批 |

- **验收门槛**：普通补丁默认 L2；凡触及 shared parser/model/bridge/core/CLI 先走 `tasks/shared-platform.md` 集成锁。绘制交付仍须三关齐备（编译/可读性 `ok=True`、对照源网表逐脚连通、独立视觉自审），缺一只能交「停止/未验收」；L3 全量须岳逐次明确授权，真机默认只碰任务书逐字点名的 V4 `test v4`（`test`/`test2` 老工程须显式放行）并走 `bridge-real` 全局锁。

## 0.6.8 绘制线开发重点（2026-12-14 启动）

[068D 轻量绘制与局部修改](draw_lightweight_068.md) 与审查线分别排期。先在四类电路上固定无坐标手调的首编读数。用 712I 单独检验简化声明、局部几何保持和型号文字重排，再处理输出取样。最后在相同缩放下做原生回读和独立盲读。保留电气与交付检查，按图面改善和所需干预决定后续投入。

**当前状态（2026-12-22）**：0.6.8 轻量绘制按 [068D](draw_lightweight_068.md) 推进；跨题型泛化已形成 713A 基线及 713B–713G 的停止证据，MCU 当前候选族停止，714A/B 隔离光耦离线回归通过（见 [draw-line](draw-line.md)）。715A–715F 是离线指定范围进展（715F 整页三关通过不等于真机或其它拓扑），716–717 多为局部通过或停止态：717G/H 停止，717K 仅 K6B HOST_OUT 交付预览单项通过、整页未验收。逐批读数见 [历史归档](../docs/archive/draw-manual-and-index-history-2026-12.md)。

## 0.6.8 审查线开发重点（2026-12-14 规划）

[068Q 审查质量与可复现性](review_quality_068.md) 从覆盖矩阵和评测基线开始。以下顺序用于分批派单，现有[产品安规专题](review_safety_068.md)按原计划推进。

| 顺序 | 工作 | 下一步所需证据 |
|---|---|---|
| 1 | Q1 列出应审对象与检查项，Q3 在改动前固定标注样本并测基线 | 可核对的分母、已知缺陷与例外、现有公开入口的原始结果 |
| 2 | Q2 将高价值检查接入常规流程，Q4 按已确认的项目范围复用设计意图和免审决定 | 正反例、同输入复跑差异、跨会话与跨项目对照 |
| 3 | Q5 从同一份结果生成报告首页，Q3 用留出样本复验 | 一分钟读报记录、误报与漏报、覆盖缺口、耗时和资源消耗对比 |


## 仍开放的非阻塞与独立项

- `pagepacking` unsat 分支回填 `nodes` 的报数口径修复（单文件、单批、带负例，不动判据/gap/max_nodes）。
- 整页成立后才谈 548E 真机；须单独真机合同，P43 不代替。
- 547G 仍是独立暂停的 agent-adjusted 收口，不因 P43/P44 关闭。
- R6 的 `L2b`/`L2c`、`529` 去耦分类空白带、`527C2` 跨视图 note 按几何分句。
- `R4 stub` 仍冻结，未经岳裁不复活；0.6.x 绘制算法与 Rust strangler 并行，算法与迁移不同批。
- 审查线 068Q 的证据与绘制线独立，不互借验收。

## 待岳拍板（不排期就不动）

- 121 反激规划落图（10-06 暂停；绘图线 201E/进针/文字行之后才轮得到）
- R4 `stub` 是否复活（冻结到 0.6.x 之后再看；前置是**去工作电脑 `About…` 读一次宿主版本**——若那是 3.2.149，懒求值会让 stub 同样不生效，真该做的是升级宿主）

## 滚动窗口（2026-12-23）

- **状态**：v0.6.8 正式版为当前 Latest，`v0.6.9-rc.2` 预发布已于 12-23 发布；第一批文档去沉积已完成并推送 `main`（`290acc14`）。当前主攻候选见「下一滚动版本」（绘制自动首稿具体缺口、068Q 审查余项），P7 原生验收缺口仍作未过边界保留。旧版本 0.5.x–0.6.3 的详细排期、038Q 原生 CBB 长表、540/200 收口与 548K–548N2 四批流水，原文在 [绘制手册与索引历史归档](../docs/archive/draw-manual-and-index-history-2026-12.md)。
- **近期方向**：绘制线先按 [draw-line](draw-line.md) 与 [`docs/draw.md`](../docs/draw.md) 的当前合同推进，P7 仍是未验收失败证据；审查线按 [review-line](review-line.md) 排；共享合同/全量/真机串行，算法与迁移不同批。
- **排期纪律**：不做全局自动布局承诺；每批只补一个缺口，机器、逐脚、视觉分开验收；未获点名不动真机，不动他人 worktree/分支，发布以 Release 为准。

| 方向 | 当前窗口 | 下一步 / 依赖 | 证据入口 |
|---|---|---|---|
| 文档单一事实源 | 现行手册原位维护当前合同，批次读数归任务书/验证目录，历史原文归跟踪归档 | 维持行数棘轮与文档测试；新规则先改合同再配负控 | `docs/archive/draw-manual-and-index-history-2026-12.md`、`tests/test_doc_wave1_pins_cleanup.py` |
| P7 原生落图回读 | 机器对账与独立视觉分别记账；布局视觉仍 fail，native symbol art 未验收 | 按 `docs/pits.md` 54–60 与 `boardwise-draw` §5C 修原生文字、旗标、出线；不把 fake/离线结果当真机 | `tasks/draw-line.md` §当前落点（2026-12-09） |
| 0.6.8 轻量绘制 | 按 068D 固定无坐标手调首编读数，核对简化声明、局部保持与型号文字重排 | 先普通电路默认画法与局部修改，再验 19 件反激；每批一个缺口 | `tasks/draw_lightweight_068.md` |
| 跨题型泛化 | 713A 四题匿名化/并联扰动；713B–713G 停止证据齐；714A/B 隔离光耦离线回归 | 转 LDO 新型号或反激分区；不扩 MCU 扫描，不复制第二套引擎 | `evidence/713*_draw/`、`tasks/713g_parallel_joint_seat.md` |
| 700AN / 700AO | 700AN 零铜规则已验但 RC 视觉判废；700AO 单模块内部网误发 port 标签未开工 | 先修 FILT 断头标签与 C1 引脚直出，再谈整页 | `tasks/700an_cross_island_wires.md`、`tasks/700ao_rc_internal_port_labels.md` |
| 717K 系列 | K6B 仅 HOST_OUT 交付预览单项通过；整页未验收 | T3 native-off-carrier 另批；其它 K5 视觉拒因不混写 | `tasks/717k_rc_mechanism_plan.md`、`evidence/717k_draw/` |
| 审查线 068Q | 068Q1b–068Q5 分批证据与留出集封存 | 按测试与对照缺口继续；与绘制线独立，不互借验收 | `tasks/review_quality_068.md`、`tasks/review_quality_068q1b.md` |
| 本地 DSH beta | 700AP 只作离线/本机证据：279 passed / 1 skipped、compile 计时 0.418/0.442/0.425 s | 不是发布、不是可迁移包、compile ok 不是视觉通过 | `tasks/700ap_dsh_beta.md` |
| 待岳裁定 | 121 反激规划落图（暂停）；R4 stub 是否复活（冻结到 0.6.x 后） | 不排期就不动；需先取得宿主版本/现场事实 | 本文「待岳拍板」节 |
| 发布纪律 | 正式版一周最多一发；同一天只发一版；daemon 与 connector 同步系列；插件自 0.6.0 起同号 | 发布以 GitHub Release 与三闸实测为准；本文件不是发布记录 | 本文顶部「发版规矩」 |

**窗口外事项**：0.6.0 之后的独立方向（语义编译层、R5 SPICE）与旧版本排期只在归档中保留；不因本轮文档瘦身重开。

### 风险与停止线

- 同一拒因连续两轮无新证据：停止并交接，不继续调预算、页框、阈值或扩大搜索。
- 每批一个缺口：不改无关模块，不把离线/夹具/伪造读数写成真机或视觉通过。
- 共享合同、parser/model/bridge/CLI 变化走 `tasks/shared-platform.md` 集成锁；算法与迁移不同批。
- 全量、真机与发布逐次授权；worktree/分支移动、删除、push、merge 不自动执行。
- 文档只保留当前合同；批次读数进任务书/`docs/verification`，历史进 `docs/archive/`。
