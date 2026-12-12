# 交接记忆 —— 换 harness / 开新会话先读这份

> **2026-11-30 重写。** 旧版 863 行里有三块已经过时：`§0 历史状态通告（2026-11-16）`、
> `§3.0 0.6.x 与发布流水（2026-11-10 及更早）`、`§3.1 审查线 issue 状态（2026-10）`。
> 它们连同逐日读数一并删除，只值一句「去哪查」：
> `PROGRESS.md`（流水账，**只 grep 不从头读**）、`tasks/TASKMAP.md`（按编号查）、
> `evidence/<批号>/`（长期依据）、`outputs/hole6xx/TRIAGE.md`（洞表原文）。
> 删除前的整份备份在 `.tmp_handoff/handoff.before.md`（本地、未跟踪）。

## 项目大致内容

- 一句话：boardwise 是立创 EDA Pro（EasyEDA Pro）的 AI harness —— 离线设计审查、把发现画回画布、
  从一条 finding 生成并执行局部修改、经本机 bridge 读写活着的编辑器。
- 稳定件三份：[`docs/roadmap.md`](roadmap.md)（当前在哪、版本骨架、五个方向、绘制主线验收锚）、
  [`docs/product-boundary.md`](product-boundary.md)（硬边界、撞车区、独有区）、
  [`tasks/TASKMAP.md`](../tasks/TASKMAP.md)（任务全图，按编号查，不按时间查）。
- 五条能力：① 离线审查（自有规则 + 主机 ERC/DRC + 数据手册闸）② 审查发现画回画布
  ③ 从一条 finding 生成并执行局部修改 ④ 经本机 bridge 读写**活着的**编辑器
  ⑤ 原理图自动绘制（`draw compile → plan → apply → lint`）。
- 仓库 `E:\boardwise`，分支 `main`；GitHub 旧址 `xianyuyijinban/boardwise` **已重定向**到
  `XiangyuYue/boardwise`（`origin` 仍写旧名，要不要改 URL 待岳定）。Python 一律用仓库自己的
  `.venv/Scripts/python.exe`；桥 daemon 默认 `127.0.0.1:61190`。

## 当前状态（2026-12-12 更新；下面 12-07、12-05 与 11-30 各段是上一版读数，保留为历史）

- **0.6.6 绘制线发布基线**：本批只纳入绘制功能与必要 shared/CLI 支撑，审查报告消费、公开 netlist/render 命令和 701 的 DSH 改动不在本批。多 group assembler 已有两组 LDO/四子岛合成回归与单组几何锚，任意组数/拓扑/CBB/真机视觉不承诺；part-first 偶数步链具名拒绝，decap 首个共享脚的 `sign` 未初始化崩溃已修。内部 `lcedaapply` 的身份、属性、脚数、baseline、runner unknown 与 PNG 校验经六缝审计加固；声明 baseline 因官方 geometry 与 bridge census 不兼容而具名 `UNVERIFIED_BASELINE`，只有空 baseline 离线计划可继续，value 写入具名 `NOT_IMPLEMENTED`。最终 Python 全量 **15979 passed / 113 skipped / 1 xfailed**，候选聚焦 **897 passed / 6 skipped**，Connector **983**、DSH **279/1 skipped**、Rust 全绿；六缝报告在 `outputs/hole066/s1…s6`。下一步是统一官方 geometry 与 census、另批决定内部写传输的公开入口，不把这些边界写成通用能力。

- **2026-12-07 主通道口径（覆盖下面 12-05 的 ③ 与下一步 2 的旧说法）**：岳当天决定
  **官方 LCEDA CLI 为主通道**，bridge/API 兼容回退，离线解析与判断层不变、写仍
  预览→授权→回读。命令面 `boardwise lceda status | preflight | drc | netlist | render` 已接顶层 CLI；
  正常标签宿主的未发布 exe + 官方 `4.1.123` 下，直接 CLI 已验 `status`
  （`runtimeVerified=true`）、`test V4` 的 `b6fbe5be75b71b39` 页 preflight complete
  与 **26 条原生 warn**（退出 0 ≠ 干净）。真实 DSH 三工具调用也已验：当前
  `d87d88fe7344edee` 页 preflight complete、原生 schematic DRC 为 0 项，只限该页。
  同一 PCB `260f9f1388330f3c` 的 cached 为 1 条网表不一致，fresh + groups 为 0 项，
  两份 `checkedAt` 并列保留。**三项消费也已验**（2026-12-07，同一真实宿主）：
  `boardwise_lceda_netlist` 38,563 B / 2,792 行 Protel2、`boardwise_lceda_render` 原生 PNG
  281,796 B / 1191×846（SHA `82C1639B…C1E750`，视觉非空）、
  `boardwise_review_official_evidence` 把 capture 合并进 `report.officialCli` 且
  `boardwise_review_read` 支持 `section=officialCli`（`VERDICT_FIELDS_CHANGED=[]`）——
  当时插件 23 个工具；报告仍 `incomplete`/76 ERROR，不写 clean/可投板。
  `E:\boardwise` 树内 exe 是 Low 完整性，注定失败，验收必须用正常标签位置或用户 Medium
  会话启动的 exe。证据 `evidence/lceda-cli-netlist/PCB1-ACCEPTANCE.md`、
  `evidence/lceda-cli-render/PCB1-ACCEPTANCE.md`、`evidence/lceda-cli-review/REAL-ACCEPTANCE.md`、
  `evidence/lceda-cli-review/REAL-DSH.md`、`evidence/lceda-cli-review/DOCS-REPORT.md`、
  `evidence/lceda-cli-dsh/REAL-CALL.md`、`evidence/lceda-cli-dsh/PCB-ACCEPTANCE.md`、
  `evidence/lceda-cli-transport/MEDIUM-ACCEPTANCE.md`、`evidence/lceda-cli-console-recon/REPORT.md`、
  `evidence/lceda-cli-docs/REPORT.md`。
- **2026-12-12 审查线**：12 月 9 日已迁移到 `getNetlistFile`。12 月 12 日用户核对 P16
  （7/7，PNG 148,377 B）与独立渲染及器件回读相符；P15 只做过目录诊断。
  [取证操作](review-sop.md#30b-官方-lceda-cli读取原生证据)及[验收摘要](../tasks/lceda_cli_acceptance.md)。
  `review-official-evidence` 当前只合并 DRC，网表和图片尚须单独取证。大于 8 MiB 的响应未实测；真实 bridge 的
  `boardwise_review_evidence` 仍被既有检查点闸阻塞；`review finalize` 因原报告 **222 项**
  人工摘要问题未签、未生成 receipt；`dsh-plugin/node_modules` 已恢复但保留嵌套误目录、
  误生成的 `pnpm-lock.yaml` 仍未跟踪未清理——不得写成「依赖事故已清理」。
- **2026-12-05 现状**：**HEAD 仍是 `d2626046`，工作树是混合未提交**——本轮的文档同步
  （`docs/roadmap.md`、`docs/architecture.md`、`docs/draw-agent-assets.md`、`docs/handoff.md`、
  `tasks/TASKMAP.md`、`tests/test_doc_claims.py`）与绘制线 700AN 规则批、官方 LCEDA CLI
  adapter 批（`src/boardwise/lceda_cli.py`、`tests/test_lceda_cli_adapter.py`）混在一起。
  备份在 `.tmp_doc_sync_20261205/backup/`；**不得 `git restore`、不得整树提交**。
- **三条线当前落点（2026-12-05）**：① 绘制线当前优先修 Test V4 反激的可读性。P11 的五岛候选通过离线编译，四岛合并试验仍受阻，现场 P11 保留原状。700AN 的跨岛零铜规则及两张视觉判废的 RC 候选留作相邻回归，RC 后续归 700AO。[绘制线派单和验收](../tasks/draw-line.md)
  ② 插件线——本机装了 `boardwise-dsh 0.6.5-beta.700an.2`（绑定独立后端，**未发布、未 apply、
  未视觉通过**，见 [`tasks/700ap_dsh_beta.md`](../tasks/700ap_dsh_beta.md)）；
  ③ 官方 LCEDA CLI——**主通道口径（2026-12-07）**：封闭只读 adapter + 顶层
  `lceda status | preflight | drc | netlist | render`；直接 CLI 的 `b6fbe5be75b71b39` 页为 26 warn，
  真实 DSH 的 `d87d88fe7344edee` 原理图页为 0 项；PCB `260f9f1388330f3c`
  cached 为 1 条、fresh + groups 为 0 项，两个 `checkedAt` 不混写；netlist/render/review
  消费三项均已验（见顶部 2026-12-07 段、`evidence/lceda-cli-netlist/PCB1-ACCEPTANCE.md`、
  `evidence/lceda-cli-render/PCB1-ACCEPTANCE.md`、`evidence/lceda-cli-review/REAL-DSH.md`）。
- **`origin/main` = `68cb477`**（审查线的 4 笔已由他们推送）；本线今天 11 笔推到了 `b7162d8`
  （`9a41a58`…`b7162d8`）。**本地 HEAD 比远端多 1 笔，就是这份文档更新本身，未推。**
- **绘制/修复线 2026-11-30 收口**（岳当天三条指令）：636B-02 删掉零读者的 `derive_archipelago_ports`
  （`9a41a58`）；639/640/643 的**共享半段 18 条**修完（`cb40726`/`8295167`/`46782db`/`31a1a07`/`a34fb34`）；
  691 留下的 `test_145d` 回归只改夹具修掉（`be8dc75`）；本线域收尾三笔 `633A-06`/`636A-03b`/`632A-05`
  （`882e893`/`21e87b8`/`761aaa0`）。**本线域的洞到此收口**，只剩三条要扩模型（见下节）。
- **逐批读数与行为变化声明**：`evidence/FIXLINE/WAVE-639.md`；总账 `evidence/FIXLINE/README.md`
  （§1 已签收、§3 仍开、§6.2 全目录闸）；交付报告 `evidence/FIXLINE/DELIVERY.md` §F–I。
- **全目录闸跑了两遍**（`-n 4 --dist loadfile`，带 `--durations` 与 junitxml）：
  第一遍 `23 failed, 14706 passed, 23 skipped, 2 xfailed, 4 errors`（24:37）；
  691b 之后第二遍 `13 failed, 14720 passed, 23 skipped, 2 xfailed`（29:09）。
  两遍 junit 逐条对表：**已修 14**（全是 `test_145d`）、**新红 0**、**仍红 13**（本批开始前就红）。
  13 条里 12 条已归因（`pcbreview.py`/`cli.py`/`dsh-plugin/` 的未提交改动、posix 执行位在 Windows、
  `test_perf02a`、`test_534`），第 13 条 `test_draw_plan_saved_page` **归因未定**——只证明与本轮无关
  （回勾：源文件换回 HEAD 版它照样红），留待其 owner。
- **工作树已是混合未提交（2026-12-05 更正上一版「很干净」的读数）**：除上面 11-30 段列的
  `PROGRESS.md`/`TASKMAP.md`（审查线）与环境产物，还有绘制线的 700AN 规则改动、LCEDA CLI
  adapter 与其聚焦测试、本轮六份文档。**仍然：不要 `git restore`、不要整树提交、不要把别人的
  未提交改动当既存红去陪跑**；同一议题的 `test_doc_claims.py` 若红在别线 hunk 上，原样披露。

## 三条线现在在哪

| 线 | 当前落点 | 入口 |
|---|---|---|
| **审查线** | 实板反馈修复循环；GitHub issue 由提出人自己关，我们只 comment「待验证」 | [`tasks/review-line.md`](../tasks/review-line.md) |
| **绘制线** | Test V4 优先验反激功率与反馈是否能顺线读通；历史缺陷按 `outputs/hole6xx/TRIAGE.md` 查 | [Agent 绘制速查](draw-agent-quickstart.md) · [任务与验收](../tasks/draw-line.md) |
| **插件线** | `dsh-plugin/` 与外部版本同号（0.6.x）；TS 侧不实现任何审查逻辑 | `dsh-plugin/README.md` |
| **迁移线** | Kimi Code → dsh；方案在仓库外 `C:\Users\xiangyu\.kbw-dsh-migration\migration-to-dsh.md` | 本文件 §还没定的 |

版本骨架见 [`docs/roadmap.md`](roadmap.md)：0.6.1 已于 2026-11-10 发布（tag `9ffeb3b`），
daemon/connector 只要求 major.minor 系列同步、补丁号独立。

## 各线下一步

**绘制缺陷的历史交接（2026-11-30）**
1. **本线域的洞已收口（2026-11-30 核实）**。`636A-03`（`97c2f13` + `21e87b8`）、`636A-04`（`7b7eb26`）、
   `633A-06`（`882e893`）、`632A-05`（`761aaa0`），以及 `634A-01/02/05/07`、`635A-01`、`633A-04`、
   `642A-02`、`632A-02`、`645-B-04` —— 逐条到 HEAD 上验过，**全部已修**（每条的文件:行或提交在
   `evidence/FIXLINE/`）。**别再拿旧清单开工。**
2. **只剩两条要扩模型，需岳点头**：
   - `628A-02`：母线仍按 net-id 序被辅助绕组抢；真判要「同绕组配对」判据，而 `CircuitSpec`
     不记绕组分界 ⇒ 要扩 shared 合同（走集成锁），不是一批能扫掉的。
   - `626A-03`：`ROLES` 词表未扩（「无角色可绑」的披露已加，`f13c0ac`/`4ca243d`）；真修会改图。
3. **`H639B-2` 的 `straight` 半条**：今天的 `TrackSegment` 没有这个字段（ARC 记录不进图），
   要做先扩 parser/geometry。
4. **10 条 `review` 域的洞（`643A-1…9`、`640A-N2`）不归本线**——岳 2026-11-30 明示「审查线有人做」。
4. 改 `drawcompiler.py` / `pagecompiler.py` 之后**必须重录引擎证据**（命令见 §怎么干活）。

**共享平台**：改动一律走 [`tasks/shared-platform.md`](../tasks/shared-platform.md) 的集成锁——
单独成批、写清调用方与回退、至少验证两个消费者的等价性。

**2026-12-05 的当前派单**

1. **Test V4 反激**。四岛试验已将输出电容 C11.1 接到分压电阻 R7.1。先处理 SEC_SW 穿 C11 和 LED_K 穿 R7，同时核对 C11、R8 的值行。逐岛通过后，再检查 `sense` 和 `compensation` 的同页摆位。五岛版的盲读、四岛版的拒绝和后续三轮排期均从绘制线任务入口查。[实测对照](../evidence/draw-sample-review/REPORT.md) · [四轮计划](../tasks/draw-line.md)
   RC 的 FILT 断头标签和 C1 引脚出线另有复现与后续任务。[700AO](../tasks/700ao_rc_internal_port_labels.md)
2. **官方 LCEDA CLI 是主通道**（岳 2026-12-07 裁；`tasks/lceda_cli_transport.md`、
   `tasks/lceda_cli_session_preflight.md`）：status/preflight/schematic DRC 已在真实宿主验过，
   真实 DSH schematic 与 PCB cached/fresh + groups 均已完成（`evidence/lceda-cli-dsh/REAL-CALL.md`、
   `evidence/lceda-cli-dsh/PCB-ACCEPTANCE.md`）。netlist、native render 与 review 消费也已验
   （`evidence/lceda-cli-netlist/PCB1-ACCEPTANCE.md`、`evidence/lceda-cli-render/PCB1-ACCEPTANCE.md`、
   `evidence/lceda-cli-review/REAL-DSH.md`）。2026-12-09 源码已改用 `getNetlistFile`，
   在 4.1.123 的 `test V4` 读到 47,399 字节 Protel2 文本，已核对长度和哈希。
   下一步接入显式选择的网表与渲染证据；检查点之后的真实 bridge 回退另验。
   [迁移验收记录](../tasks/lceda_cli_netlist_file.md)与[多页选图](../tasks/lceda_cli_render_zip.md)。
   多 session 显式选择，不自动 open/stop/close/abort/mode switch/切页，不跑任意 JS，
   只碰任务书点名的 `test V4`。bridge 保留为兼容回退，不拿任一方替代离线模型或 verdict。
3. **本机 beta 不是发布**：`boardwise-dsh 0.6.5-beta.700an.2` 的读数与边界在
   [`tasks/700ap_dsh_beta.md`](../tasks/700ap_dsh_beta.md)；要发版仍走三闸与岳的字。

## 先读哪几份（入口路由）

| 什么时候 | 读哪份 |
|---|---|
| 动手之前（任何一次） | [`AGENTS.md`](../AGENTS.md)——红线 + 项目地图；**dsh 原生自动读它** |
| 审查 SOP（何时加载 / 闭环 / R1–R3 / 坑表 / 命令面） | `.kimi-code/skills/boardwise/SKILL.md` 与 `.agents/skills/boardwise/SKILL.md`，**逐字节相同的两份**，`test_doc_claims` 盯着 |
| 绘制线专项裁决（分岛/合岛、成对支路、机器闸与视觉闸分工） | 同目录的 `boardwise-draw/SKILL.md`（也是两份同步） |
| 现在在哪 / 版本骨架 / 方向 | [`docs/roadmap.md`](roadmap.md)（**稳定层**） |
| 做什么、不做什么 | [`docs/product-boundary.md`](product-boundary.md) |
| **V3 / V4 边界（唯一口径）** | [`docs/v3-v4-boundary.md`](v3-v4-boundary.md) |
| 任务全图（编号 / 状态 / 证据） | [`tasks/TASKMAP.md`](../tasks/TASKMAP.md) |
| 下一版排期 | [`tasks/SCHEDULE.md`](../tasks/SCHEDULE.md) |
| 查历史细节 | `PROGRESS.md`——**不要从头读**，只在需要时 grep |

深水区各自的权威件：审查操作细节 [`docs/review-sop.md`](review-sop.md)｜画法
[`docs/draw.md`](draw.md)｜桥协议全表 [`docs/bridge.md`](bridge.md)｜真机坑全表
[`docs/pits.md`](pits.md)｜测试与保密闸地图 [`docs/testing-doctrine.md`](testing-doctrine.md)｜
画法风格规格 [`docs/schematic-style-spec.md`](schematic-style-spec.md)。

## 铁律索引（为什么、怎么做都在权威件里，这里只指路）

| 铁律 | 权威件 |
|---|---|
| 不动 git（commit/add/checkout/restore/push 逐次经岳点头）；**删除一律进回收站**（禁 `rm`/`rm -f`/`unlink`，临时目录/变异备份也没有例外） | `AGENTS.md` §红线；SKILL.md §7（Windows 原生通道写法） |
| 真机写操作前：**R1 身份判定**（`doc.list` 焦点工程名与任务书**逐字一致**）/ **R2 事故申报**（证据不足只许报「异常待裁」）/ **R3 找不到 ≠ 已清** | SKILL.md §4；`tasks/012-basic-experience.md` |
| 只碰任务书**逐字点名**的测试工程；真实工程是禁地（`CH340G.eprj2` 等一律不许写） | SKILL.md §4 |
| 工程容器文件（`.epro2/.eprj2/.eprj3/.epru/.esch/.epcb`）**永不入库**，派生副本同罪 | SKILL.md §4 R4；`tools/check_repo_hygiene.py` |
| 公开产物里公司板只用 `PCB1/PCB2/PCB3` 匿名代号 | SKILL.md §4 R4b |
| **绘图交付三关**：`ok=True` 自审闸 → 连通回验 → 视觉自审，缺一关不许端 | `docs/schematic-style-spec.md`；`boardwise-draw/SKILL.md` |
| 文档里 load-bearing 的声明必须**机器可验**（文案不许跑赢数据） | SKILL.md §7；`tests/test_doc_claims.py` |
| 发布闸三闸（挖洞 swarm / 上机 / 实测）缺一不发；何时发由岳定 | `docs/testing-doctrine.md` §发布闸；`docs/roadmap.md` §1 |
| 新增 bridge 动作三处同步（`protocol.py` 目录 + connector handler + `docs/bridge.md` §4） | SKILL.md §7 |

## 怎么干活

**四线（全绿才交卷）**

```bash
.venv/Scripts/python.exe -m pytest tests/ -q -n 6 --dist loadfile --basetemp=.tmp_pt_home
cd connector && npm test && npm run typecheck
cd dsh-plugin && npm run typecheck && npm test && npm run build
cd rust && cargo fmt --check && cargo clippy -- -D warnings && cargo test
```

- `--basetemp` 一个字都不能省（Windows 上否则汇总行被吞、假 exit 1）；单 run 上限 6——
  `-n auto` 打满主机被岳叫停过，`--dist load` 会把同文件的测试对拆到不同 worker；
  多前场并行时各用各的 `.tmp_pt_<批名>`。
- **日常小批不跑全量**：按任务书跑受影响测试 + 变异；全量与真机只在集成点/发布验收跑，
  且先算影响面。**闸的范围按调用图算，不按「本批改了哪些文件」算**——2026-11-30 的教训：
  固定 149 文件子集漏掉了 `test_145d`，691 的行为改动因此一直没被发现。
- **引擎证据三连**（改 `drawcompiler.py`/`placement.py`/`pagecompiler.py` 之后）：
  `evidence/548P126/replay/replay.py` → `.tmp_631b/refresh_provenance.py` →
  `test_620a_replay_engine_current` + `test_618_p126_provenance`（应 7 passed）。
- **在 dsh 里跑测试**：pwsh 工具给子进程套受限令牌 ⇒ basetemp 只能落工作区；
  `BOARDWISE_HOME=<工作区内路径>` 可救进程闸的槽文件；`tests/test_193_secrecy_hooks.py`
  在本机会转 skip（环境红，不是代码回归）。
- **子代理纪律**：一批一个缺口 / 一个文件域，串行小批，半小时内交卷；整机全量并发槽只有 2；
  探针单进程；长命令带 timeout；交卷前收干净自己起的 daemon 与后台任务。
  派单必须写全六节（前因后果 / 树状态 / 文件域与禁触 / 交付与变异 / 纪律红线 / 预算与格式）。
- **证据与目录惯例**：长期依据 `evidence/<批号>/`，可重跑产物 `outputs/review/<批号>/`，
  一次性探针 `.tmp_<批号>/`，pytest 用独立 `.tmp_pt_<批号>`；`evidence/`、`outputs/`、
  `.tmp_*` 默认 gitignore，**未跟踪/ignored 不等于可回收**。
- **变异验证 ≥2**：`cp` 备份 + `sha256` 还原，**禁用 `git checkout --`/`git restore`**（它拉回
  HEAD，会把别人未提交的改动整个冲掉）；append 落盘后立刻 `grep -c` 独立计数防双执行。

## 还没定的（换会话 / 换 harness 时别自作主张）

- **E: 盘三项待岳拍板**：`E:\boardwise-sources-backup-20261015`（21MB，与 `blocklib/sources/`
  逐字节冗余）、两个 mirror（10-15 历史清洗前旧历史的**唯一**副本，共 85MB）、11 个注册旧实验
  worktree（约 1.2GB，均有未提交或独有证据）。**当前无安全回收项**，逐批归档裁定，
  不按旧写法直接 `git worktree remove`。
- **迁移方案 §5 的 Q1–Q14 全部待岳裁**：主代理载体（Web / Desktop / headless）、`DSH_HOME`
  要不要做一次性 pnpm 重链、子代理模型接不接第三方网关、cron 怎么接、阶段 2 做哪几个 layer。
  方案里的【推断】不是裁决。
- **地网旗标降级的电源类问题待岳裁**：`_label_fallback` 现在只对 gnd 类改旗标；power 类
  （如 `HVDC`/`SEC_12V`）仍按 520E 落网络标签——岳的 520E 与 530A 两条裁定在这里冲突。
- **`origin` 的 URL 是不是改成 `XiangyuYue/boardwise`**：旧地址仍重定向，改了更干净，但这是
  仓库级改动，等岳发话。
- **版本**：`v0.6.1` 已发；`v0.6.x` 起做 V4 适配。发版节奏与阻塞项见
  `docs/roadmap.md` 与 `tasks/SCHEDULE.md`，别在这里抄第二份。
