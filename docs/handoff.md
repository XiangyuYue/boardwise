# 当前交接与入口路由（供换 harness / 新会话了解状态）

> **定位：只作当前状态与入口路由，不作规则来源，不堆逐批流水。**
> **新会话或上下文压缩续接后，必须先读 [`AGENTS.md`](../AGENTS.md) §0（现行文档与路线铁律）与现行两份 SKILL 原文，再读本文件了解状态**；严禁凭本文件、交接摘要或旧对话记忆代替阅读现行 SOP 去开发或画图。凡本文件与现行 SOP 不一致，一律以现行 SOP 原文为准。
> 2026-11-30 至 12-16 叠在这里的旧“当前状态”（含 715A–717K 逐批读数、2026-12-05 混合工作树快照、旧 HEAD/未推读数）已**原文**移入跟踪归档
> [`docs/archive/handoff-history-2026-12.md`](archive/handoff-history-2026-12.md)；再早的历史查 `PROGRESS.md`（**只 grep，不从头读**）。

## 项目大致内容

- 一句话：boardwise 是立创 EDA Pro（EasyEDA Pro）的 AI harness —— 离线设计审查、把发现画回画布、从一条 finding 生成并执行局部修改、经本机 bridge 读写活着的编辑器，以及受控局部绘制修复（主链为 `agent-adjusted` 工作单 → `edit plan --move` → `edit apply`；`draw compile` 仅为可出初始草稿的辅助链）。
- 稳定件三份：[`docs/roadmap.md`](roadmap.md)（当前在哪、版本骨架、五个方向、绘制主线验收锚）、[`docs/product-boundary.md`](product-boundary.md)（硬边界）、[`tasks/TASKMAP.md`](../tasks/TASKMAP.md)（任务全图，按编号查）。
- 仓库 `E:\boardwise`，主分支 `main`；GitHub 旧址 `xianyuyijinban/boardwise` 重定向到 `XiangyuYue/boardwise`（`origin` URL 是否改见「还没定的」）。Python 一律用 `.venv/Scripts/python.exe`；桥 daemon 默认 `127.0.0.1:61190`。

## 当前状态（当前事实快照；实时分支与版本号以 `git` 与配置文件读数为准）

- **本地基线回退与路线归位（岳裁决，当前事实）**：本地 `main` 已回退到整页自动编译器扩充潮（`jointcompile`、紧凑自动布局扩充等）与 FOC 自动绘制错误尝试**之前**的状态（基点 `b57f8ba`），其后仅保留 `AGENTS.md` 现行文档与路线铁律及本交接更新。**已回退内容不再作为代码基线或可用工具宣传**：`jointcompile` 自动整页编译器扩充、`LcedaApplier` 在线落地扩充、错误的 A2 视觉验收报告均已从本地 `main` 移除。临时 FOC 立创工程与 motor 任务 worktree/分支已清理；19 个 `wp-*` worktree（约 2.13 GB，均零未提交改动）与已 bundle 备份的 19 个 `task/wp-*` 分支已按岳批准送回收站/删引用并 `git worktree prune`，9 条旧账本占用已由官方 release 释放（bundle 备份在本地 gitignored `.tmp_cleanup_backup_20261226/` 留档）。push 实测事实：12-23 晚至 12-24 早有 3 次 push 把 24 个 `wp-*` 提交推上了 GitHub `origin/main`（至 `fe86edf`）；本次已按岳批准将 `fe86edf` 推为远端归档 tag `archive/wp-pre-rollback-20261224`，并在 0 批后收敛远端 `origin/main` 与本地 `main` 对齐至 `c0b726e`。
- **绘制路线当前口径**：严格按 `AGENTS.md` §0、`boardwise-draw` SKILL 与 [`docs/draw-agent-assets.md`](draw-agent-assets.md) 的 **agent 主链（`agent-adjusted`：`draw move-propose` → `edit plan --move` → `moveblock` → 授权 `edit apply`）** 或现行 `.eprj3` 离线工程生成手册执行；`draw compile` 只是辅助草稿链，编译失败必须转 `agent-adjusted` 或如实报受阻。**画图任务默认零引擎/编译器/执行器代码改动**（除非最小复现证明缺口且经岳事先批准）。
- **丙校准实测与 03 审查状态**：Phase 0 无污染校准对照实测（`ref-calib-1226`）与两名独立 critic 03 审查修正已完成，证据报告路径 `docs/verification/ref-calib-1226/REPORT.md`（行内代码路径）。参考 stock `pages` 电气逐脚 5/5 精确、直通快（约 0.1s），但有 S-16 电源地网标、官方 `format validate` 0E/1W（缺 CANVAS）等偏差，且 `build.py` 在 flyback 实测铜线短接不可作生产链；boardwise 辅助 `draw compile` 3/5 走 topology search、MCU 多接源未提及脚、离线移动 `edit plan --move` 16/16 被拒，双方宿主三关均未做/未验收。丙校准已收口；岳 2026-12-26 终裁 C1 主路线为 **Agent 泛化**：当前由独立 Agent 先用现有受守卫工具与官方工具自主成图（先能画→画对→画好），**R-B 给 A 底稿与待选 R-B/R-C 均已撤销**（`easyedatool` 只作独立双绘中隔离运行的 B 侧对照，R-C 不作默认），旧四题只作回归集不作陌生泛化证据；自有白纸三关能力尚未证明已通。**阶段一 `draw-gen-s1` G01–G05 与 GOV1 已完成合入本地 main**（证据 `docs/verification/draw-gen-s1/`：G01 参考流程与 B 作业手册、G02 工具矩阵、G03 七桶差距与 STAGE2 计划、G04 通用手册 `docs/draw-agent-workflow.md` 及模板、G05 双绘台账脚本 42 自测与 4 变异全过）；**安全事件（12:19:58）**：G02 裸拉官方 `lceda-pro.exe` 探针窗口内岳立创实例（主 PID 48884 等 5 个进程属同一实例）全部优雅退出，当前无 `lceda-pro` 运行；已立裸 exe 探针硬禁令（`docs/verification/draw-gen-s1/INCIDENT-official-exe-gui-exit.md`），**进度更新**：`audit-page` 两处离线检查⑦（GAP-15 负 y 坐标框混比、GAP-16 同 lineGroup/JUNCTION 并查）已获批修复并合入本地 main（仅离线审计工具，聚焦 67 过）；DEV-01/02/03 三道开发题的 B 侧参考图已由 3 个独立 B 责任子代理离线画出并封存于 gitignored 目录 `.tmp_b_side/s2_r0/B/`（首稿 r00 与终稿 final 均哈希封存，宿主三关未做，B 图不入 git、不给 A 看）；A 侧三份自包含任务书与同 SHA 题面已预置于 gitignored `.tmp_a_side/s2_r0/A/`，当前按 R3 等岳手动打开立创并打开 `test v4` 后，由主代理分配 `test v4` 空白页并逐题串行派发 3 个 A 唯一责任子代理（同预算 40 顶层调用/35 分钟），再对 B 封存件做宿主核验并派 C/D 独审对比；岳已授权主代理自主派子代理按阶段推进并执行 A/B 独立双绘（参考项目画一张、我们的责任子代理画一张，**一张图只由一个子代理负责**）。
- **FOC 四页电机驱动板任务现状**：此前两版尝试（A2 单页编译/手搓、A3 四页子代理手写坐标与 `.esch2`）均因路线错误废弃，相关立创工程 `MotorDrive48_A3` / `MotorDrive48_3Comm` 与临时产物已送回收站清理，仓库内不保留其结果文件。岳指定的参考与逆向项目为 `D:\dsh\pcbclitool-re\`（离线工程生成工具 `easyedatool`）。下次重开 FOC 绘制必须先用只读方式研究该参考工具与现行 SOP，向岳提交基于参考回放/离线工程生成而非自造编译器的方案并获批准后再开工。
- **版本状态**：最新正式版仍是 `v0.6.8`（2026-12-22 发布，非 prerelease、GitHub Latest；tag `v0.6.8` → `8ed670f`），见 [v0.6.8 发布说明](releases/v0.6.8.md) 与 [验收记录](releases/v0.6.8-verification.md)。最新预发布候选 **`v0.6.9-rc.2` 已于 2026-12-23 发布**（`prerelease=true`，不抢 Latest；轻量 tag `v0.6.9-rc.2` → `dce1257`），见 [v0.6.9-rc.2 发布说明](releases/v0.6.9-rc.2.md) 与 [验证记录](releases/v0.6.9-rc.2-verification.md)；前一预发布 `v0.6.9-rc.1`（tag 指向 `9f2c3ca`）保留未动。远端 `origin/main` 已包含发版准备 commit `dce1257` 与验证记录 commit `64f3cfe`，最新 HEAD 以 `git log -1 origin/main` 为准。
- **远端与版本一致性**：经本次批准的收敛推送，远端 `origin/main` 与本地整理后的 `main` 对齐（含 R1–R4①/R3、D1–D4、`_rail_flag_seat` S-22 修复、§0 铁律与 0 批文档收口，不含已作废的 `wp-*`/`jointcompile` 绘制提交；作废远端 tip `fe86edf` 保留在远端 tag `archive/wp-pre-rollback-20261224`）。`pyproject.toml` 当前版本为 `0.6.9-rc.4`，其余各包版本号以对应 `package.json` / `Cargo.toml` 文件实际读数为准。
- **`v0.6.9-rc.2` 验收与未跑边界（分开记账）**：L2 `release`（轮次 `release-f142c840db`）一次通过：20 个精选 pytest 文件 **538 passed, 1 skipped, 0 failed**，connector / DSH / Rust 三组件全绿（DSH vitest 387 passed / 1 skipped，Rust clippy `-D warnings` 0 告警），3 个附件保密闸通过（exe 内 564 个压缩流），GitHub 4 个附件下载回读与本地、服务端 SHA-256 三方全一致。**未跑 L3 全仓 pytest**（未授权）；**L4 未通过**（基线 8/14 未重跑）。光耦共地审查盲区仍未修（`PGND`/`GND` 并成同一网络时 `review` 不会报隔离错误，不能把审查通过当隔离合格）；重号第 2+ 副本仍不写 `net.pins`（`unproven_nets` 截断披露保留）。基线既有红 `tests/test_200a_report_integration.py::test_json_keeps_the_three_arrays_and_gains_no_part_list`（`frontPage`/`questions` 键，在未改动的 `e000b07` 上即 `1 failed, 11 passed`）未改未藏，已在 Release 披露。v0.6.8 发版时的 18 个基线红此前已在本地 `main` 清零。
- **本周期审查收尾（候选 2）**：`boardEndpoints` 模型与离线/在线汇总已进 `board-report.md` / `report.md` 后部附加小节（无数据或全零端点时逐字节不输出，不动首屏与 `conclusion`），`checkup --resume` 在 `deepcopy(entry)` 副本上实时补算而不写冻结 checkpoint、不改 `findings`/`checksRun`（主代理 M1–M3 变异先红后恢复 SHA-256，合入 merge `4e18bbe`，主仓 5 个关联文件 89 passed）。重号 `net.pins` 截断只读评估已落（`docs/verification/dup-net-pins-assessment-1223.md`）：保留防「一脚多网」污染设计不改 parser，方向 A 报告分桶披露列为后续候选 R1。另有 `review finalize --dry-run`、`parts hunt --cache-only`、重号 `Add into BOM`/`Convert to PCB` 三档（`DuplicateDesignators`）、bridge `offset`/`withHash`/`snapshotHash` 可选参数随本版交付（详见发布说明）。
- **徽章原理图与绘制 SOP（候选 3 / 4）**：岳裁决徽章只画原理图、不做 PCB（旧四层 PCB/Gerber/下单目标作废，绝不恢复执行）。「提示符徽章」工程在本地 `E:\LC Project\提示符徽章`（`.eprj3` 三页，工程文件不入 git；岳的 `test v4` 与 61190 bridge daemon 未动）。P2/P3 共 256 个 LED 阴极 `LCOM`/`RCOM` 标签已搬到各自短桩外端点上方、32 个母线 `LROW`/`RROW` 标签对齐母线顶端；三关实测：官方 `format validate` 0E/0W、宿主 Protel2 回读 73/73 网络精确相等 + 31/31 NC + 294 器件 + 0 串网、渲染视觉与像素审计 `touchGreen=0, touchRed=0` 通过（ERC 0 error，仅 9 组原有 `ATTRMATCHCODE` warn）。README 展示图 `docs/assets/badge-schematic-p2.png` / `p3.png` 已换新。`.eprj3` 工程级离线生成路线已固化进 `docs/draw.md` 与双份 `boardwise` / `boardwise-draw` SKILL（文档钉通过）。P07 声明型内联与上游 opt-in `enrich_auto_first_draft` 已在 `main`（离线原尺 `P01–P08` + `hiddenA` 显式声明下 **15/15** 过尺；`P07_chain` 未声明裸输入引擎仍 abstain；6 件隔离光耦原生三关已过（`b143ade`，上游显式声明编译 + 4 处地脚 `agent-adjusted` 修正，独立视觉 PASS），P07 支路亦过三关（页 `2e2aa107ff1f4ba7`，`saved_unverified` 已披露）；两者均限特定声明样例不外推，MCU 加 `native-attr` 可消 grammar 但 D3 源网表脚冲突（`BOOT0_N` 接 `U1.12(PA0)`）改接 61 还是改网名仍待设计者确认）。离线证据见 `docs/verification/auto-spec-enrich-1222/REPORT.md`、`docs/verification/p07-inline-1222/REPORT.md`、`docs/verification/pwr-vcc-profiles-1222/REPORT.md`（离线简化预览非原生字锚校准）。
- **DSH 绘制工作流与本地未推送状态（2026-12-23 本地集成更新）**：`boardwise_draw_workflow` 已连同修复（工具列表末尾追加、单 `pre-execute` 槽不变、宿主 `tools.guard` 可用时按 Session 单调拒绝五个离线绘制工具）合入 `main`（已在 `b57f8ba` 基线内、属远端 `origin/main` 祖先；原 `wip/dsh-draw-workflow-unfinished` 分支保留未删，`wip/drawapply-carrier-legs-untested` 仍未合入未动）；两份 `boardwise-draw` SKILL 与 `docs/draw-agent-quickstart.md` 已同步。已打开的 DSH 会话不会热加载新工具，须在加载新版 `dsh-plugin` 的会话中才会出现 `boardwise_draw_workflow`。
- **测试入口与分级**：`tools/release_check.py`；普通补丁默认 L2；环境修复只复测失败项和关联用例（`retry-failed`）；同版 L3 全量须岳逐次明确批准。L0/L1/L2/L3 分级定义见 `docs/testing-doctrine.md`。

## 长期边界与历史负结果锚（防夸大、防重走弯路）

- **P7 原生落图视觉未过（2026-12-09）**：test V4 新 P7（`f22507d3d27273da`）离线逐脚对账通过，但独立布局视觉 **fail**、native symbol art 未验收，**不得写成通过或交付**；七条新坑见 `docs/pits.md` 54–60，操作清单见 [`docs/draw.md`](draw.md)，失败证据 `evidence/doorlock-a2-engineered/native-v2/`。
- **十月模板与约束负结果（2026-12-09 复核）**：反激整页 `0 candidates`、golden 仅 `49→47`，换皮模板＋约束＋硬闸不是新答案；可复用的是审查、证据与受控局部修复的 `reference-replay`，新的自动整页须逐案批准并带新证据，不宣称泛化（详见 `docs/pits.md` 60 与 [`docs/product-boundary.md`](product-boundary.md)）。
- **RC 内部端口与 LCEDA session 入口仍有效**：700AN 跨岛零铜规则已落，但 RC 单岛机器绿候选曾独立视觉判废，后续 RC 内部网 port 标签任务见 [`tasks/700ao_rc_internal_port_labels.md`](../tasks/700ao_rc_internal_port_labels.md)（700AO）；LCEDA 会话预检纪律见 [`tasks/lceda_cli_session_preflight.md`](../tasks/lceda_cli_session_preflight.md)。

## 官方 LCEDA CLI 主通道与已验证据（2026-12-07 主通道口径）

- **口径与环境**：2026-12-07 主通道口径下官方 LCEDA CLI 为主通道、bridge 为兼容回退，写仍预览→授权→回读；`boardwise lceda status | preflight | drc | netlist | render` 已接顶层 CLI。必须在**正常标签宿主**运行（`E:\boardwise` 树内 Low 完整性 exe 会失败），见 `evidence/lceda-cli-transport/MEDIUM-ACCEPTANCE.md`。
- **原理图页两页读数不混写**：直接 CLI 在 `b6fbe5be75b71b39` 页 `runtimeVerified=true`、preflight complete、有 26 条原生 warn（退出 0 不是干净）；另一页 `d87d88fe7344edee` 在真实 DSH 下 preflight complete、原生 schematic DRC 为 0 项，仅限该页，证据 `evidence/lceda-cli-dsh/REAL-CALL.md`。
- **PCB cached/fresh 分开**：PCB `260f9f1388330f3c` cached 为 1 条网表不一致、fresh + groups 为 0 项，两个 `checkedAt` 并列保留（`evidence/lceda-cli-dsh/PCB-ACCEPTANCE.md`）。
- **三项消费已验（2026-12-07）**：`boardwise_lceda_netlist` 取回 Protel2 `38,563` B / 2,792 行（`evidence/lceda-cli-netlist/PCB1-ACCEPTANCE.md`）；`boardwise_lceda_render` 原生 PNG `281,796` B / 1191×846（`evidence/lceda-cli-render/PCB1-ACCEPTANCE.md`）；`boardwise_review_official_evidence` 合并进 `report.officialCli`（`officialCli` 节）且 `boardwise_review_read` 支持 `section=officialCli`、`VERDICT_FIELDS_CHANGED=[]`，但报告仍 `incomplete`（`76` ERROR），不可写 clean（`evidence/lceda-cli-review/REAL-DSH.md`）。
- **后续通道变化指针**：网表改走 `getNetlistFile`（[`tasks/lceda_cli_netlist_file.md`](../tasks/lceda_cli_netlist_file.md)）与多页 ZIP 选图（[`tasks/lceda_cli_render_zip.md`](../tasks/lceda_cli_render_zip.md)）；大响应/未签摘要等边界以 [`evidence/lceda-cli-p3p4/INTEGRATION.md`](../evidence/lceda-cli-p3p4/INTEGRATION.md) 与各任务书为准，多 session 不自动 open/stop/切页、不跑任意 JS。

## 三条线现在在哪与各线下一步（只指路，详细派单在入口文件）

| 线 | 当前定位与下一步入口 | 派单 / 权威件 |
|---|---|---|
| **审查线** | `v0.6.9-rc.2` 预发布已交付审查可信度修复与候选 2 收尾；子代理/swarm 默认在任务 worktree 非 `main` 分支开发（本地 `main` 合并由唯一 Integrator 令牌执行，全部未 push）；R1/R2/R4① 与 R3（并列视图 `placement_pin_view`，merge `e23d9d2`，不动 `net.pins` 截断与 findings）已本地合入；R4② L4 已复评（`docs/verification/l4-recheck-1223/REPORT.md`）但 `l4Passed=false`（缺工程师签核独立高风险真值与合法例外）；R5 发版/push/connector bump/L3 全量待岳拍板；`test_200a` 基线红已修复；live 审查路径本轮未新验；GitHub issue 由提出人自己关，我们只 comment「待验证」 | [`tasks/review-line.md`](../tasks/review-line.md)、[`tasks/review_quality_068.md`](../tasks/review_quality_068.md) |
| **绘制线** | **当前第一准则（岳 2026-12-29）：先读 `AGENTS.md` §0——绘制对标 EasyEdaTool（`D:/dsh/pcbclitool-re`）按声明式离线生成 `.eprj3` 路线发展，旧 `agent-adjusted` 与编译规划闸链已冻结待砍重做**；新建多页 `.eprj3` 离线生成路线已入 SOP；徽章三页原理图已交付过三关（按岳裁不做 PCB）；D1 已接 `draw eprj3` 四个离线子命令（merge `46e43ae`，未跑官方 `format validate`；`ensure-lib`/`place-labels` 留模块层）、D3 脚冲突侦察、D4 工作流均已合入 `main`；D2 光耦（`b143ade`，`agent-adjusted` 后三关过）与 P07（页 `2e2aa107ff1f4ba7`，`automatic` 上游显式声明后三关过，见行内路径 `docs/verification/d2-p07-native/REPORT.md`）原生三关均过；`_rail_flag_seat` S-22 修复已合入（merge `55df44a`），本地 `test_618` 历史几何钉红 3 条（`test_620a` 过）按合同未改期望待岳裁。**岳历史裁定（2026-12-26，路线部分已被 2026-12-29 新裁覆盖）：绘制目标改为 Agent 泛化，独立 Agent 先用现有受守卫工具自主成图（先能画→画对→画好），`easyedatool` 只作隔离 B 对照，撤销 R-B 给 A 底稿与待选 R-B/C、旧四题只回归；全生命周期 C1/C2/C3 长期目标保留（Phase 1 优先陌生题独立成图，不以 C2/C3 闭环为首次双绘前置），通用编译器算法扩充判错、原理图绘制优先（审查线暂不独立推进），丙已收口，阶段一 `draw-gen-s1` 已启动：G01/G02/GOV1 在途，G03–G05 排队；岳已授权主代理自主派子代理按阶段推进并执行 A/B 独立双绘（参考项目画一张、我们的责任子代理画一张，**一张图只由一个子代理负责**——每图唯一责任绘图子代理管 01/02 到底，禁按功能岛拆多人拼画、禁主代理代画或 A/B 互代，主代理只统筹与验收不画整图，03/C/D 全新上下文只审不画、退回该图唯一责任子代理另存轮次修订且首稿封存；白纸三关能力未证已通）；长期流程总纲 [`docs/draw-development-process.md`](draw-development-process.md) 为绘制开发必读**；`BOOT0_N` 改法待设计者定；P7 未验收锚不变 | [`docs/draw-development-process.md`](draw-development-process.md)、[`tasks/draw-line.md`](../tasks/draw-line.md)、[Agent 绘制速查](draw-agent-quickstart.md) |
| **插件线** | `dsh-plugin/` 与外部版本同号（当前 `0.6.9-rc.2`），TS 侧不实现审查逻辑；connector 当前 `0.6.4`（含新可选参数）；未完成的工作流改动不得绕过挂载/listener 合同混入 | `dsh-plugin/README.md`、`tasks/shared-platform.md` |
| **共享平台与迁移** | shared parser/model/bridge/core/CLI 改动走集成锁；Kimi Code → dsh 深度 harness 化为 2027-03 方向记录（见 roadmap §9） | [`tasks/shared-platform.md`](../tasks/shared-platform.md)、迁移方案 Q1–Q14 待岳裁 |

- 改 `drawcompiler.py` / `pagecompiler.py` / `placement.py` 之后必须重录引擎证据（命令见「怎么干活」）。
- **12-19 周六拍板的多代理三阶段方向**：主代理统筹，单图按 `01 规划 → 02 整图绘制 → 03 独立审查` 串行换上下文（不按模块并行拆代理），报告与独立验收分离、靠共享文档交接；审查线嵌 01/02/03 三阶段复用；「画出来」与「画对」职责分栏。整理件见 [draw-staged-collaboration-contract.md](draw-staged-collaboration-contract.md) 与 `docs/roadmap.md` §4C。注意它目前是**本地离线合同与回放验证**（本地 `evidence/draw-contract-7e99/`），未接生产 CLI / DSH 自动调度，P4 留出扩投门槛未达；与上面未合入的 `boardwise_draw_workflow` 不是同一件事。
- 2026-11-30 收口的历史洞表只剩需扩模型的旧候选（`628A-02` 绕组分界、`626A-03` ROLES 词表、`H639B-2` straight 字段），明细查 `evidence/FIXLINE/README.md`，**别拿旧清单直接开工，先核对最新代码与 `tasks/TASKMAP.md`**。

## 先读哪几份（入口路由）

| 什么时候 | 读哪份 |
|---|---|
| 动手之前（任何一次） | [`AGENTS.md`](../AGENTS.md) **§0 现行文档与路线铁律** + 红线；**dsh 原生自动读它**；本文件仅补充当前状态 |
| 审查 SOP（何时加载 / 闭环 / R1–R3 / 坑表 / 命令面） | `.kimi-code/skills/boardwise/SKILL.md` 与 `.agents/skills/boardwise/SKILL.md`，**逐字节相同的两份**，`test_doc_claims` 盯着 |
| 绘制线专项裁决（分岛/合岛、成对支路、机器闸与视觉闸分工） | 同目录的 `boardwise-draw/SKILL.md`（也是两份同步） |
| 现在在哪 / 版本骨架 / 方向 | [`docs/roadmap.md`](roadmap.md)（**稳定层**） |
| 做什么、不做什么 | [`docs/product-boundary.md`](product-boundary.md) |
| **V3 / V4 边界（唯一口径）** | [`docs/v3-v4-boundary.md`](v3-v4-boundary.md) |
| 任务全图（编号 / 状态 / 证据） | [`tasks/TASKMAP.md`](../tasks/TASKMAP.md) |
| 下一版排期 | [`tasks/SCHEDULE.md`](../tasks/SCHEDULE.md) |
| 查历史细节 | `PROGRESS.md`（**只 grep 不从头读**）；12 月上中旬交接快照查 [`docs/archive/handoff-history-2026-12.md`](archive/handoff-history-2026-12.md) |

深水区各自的权威件：审查操作细节 [`docs/review-sop.md`](review-sop.md)｜画法 [`docs/draw.md`](draw.md)｜桥协议全表 [`docs/bridge.md`](bridge.md)｜真机坑全表 [`docs/pits.md`](pits.md)｜测试与保密闸地图 [`docs/testing-doctrine.md`](testing-doctrine.md)｜画法风格规格 [`docs/schematic-style-spec.md`](schematic-style-spec.md)。

## 铁律索引（为什么、怎么做都在权威件里，这里只指路）

| 铁律 | 权威件 |
|---|---|
| **分区 git 纪律**（岳 2026-12-22 晚更新）：本地 `main` 的 commit/合入本地 `main` 由主代理/Integrator 按既定任务自主执行并逐笔核销一次性令牌（不再逐次经岳点头），**push 到远端仍逐次经岳批准**；派单任务 worktree 非 main 分支内按 `.boardwise-task.json` 白名单可自主小批 commit（禁 `-A`，Worker 禁碰 main）；禁 `checkout --`/`restore`/`reset --hard`；**删除一律进回收站**（禁 `rm`/`rm -f`/`unlink`） | `AGENTS.md` §红线与 Swarm 硬约束；`tools/check_git_governance.py`；SKILL.md §7 |
| 真机写操作前：**R1 身份判定**（`doc.list` 焦点工程名与任务书**逐字一致**）/ **R2 事故申报**（证据不足只许报「异常待裁」）/ **R3 找不到 ≠ 已清** | SKILL.md §4；`tasks/012-basic-experience.md` |
| 只碰任务书**逐字点名**的测试工程；真实工程是禁地（`CH340G.eprj2` 等一律不许写） | SKILL.md §4 |
| 工程容器文件（`.epro2/.eprj2/.eprj3/.epru/.esch/.epcb`）**永不入库**，派生副本同罪 | SKILL.md §4 R4；`tools/check_repo_hygiene.py` |
| 公开产物里公司板只用 `PCB1/PCB2/PCB3` 匿名代号 | SKILL.md §4 R4b |
| **绘图交付三关**：`ok=True` 自审闸 → 连通回验 → 视觉自审，缺一关不许端 | `docs/schematic-style-spec.md`；`boardwise-draw/SKILL.md` |
| **现行文档优先、`agent-adjusted` 是主链不是绕闸、画图不改编译器** | `AGENTS.md` §0；`docs/draw-agent-assets.md` 主链小节；`boardwise-draw/SKILL.md` §4/§6 |
| 文档里 load-bearing 的声明必须**机器可验**（文案不许跑赢数据） | SKILL.md §7；`tests/test_doc_claims.py` |
| 普通补丁默认 L2，L3 须明确授权，何时发由岳定 | [分级发布规则](testing-doctrine.md#发布闸)、`docs/roadmap.md` §1 |
| 新增 bridge 动作三处同步（`protocol.py` 目录 + connector handler + `docs/bridge.md` §4） | SKILL.md §7 |

## 怎么干活

**接手先看 `tools/release_check.py report`**。Python 用 `.venv/Scripts/python.exe`。

```bash
.venv/Scripts/python.exe tools/release_check.py report
.venv/Scripts/python.exe tools/release_check.py focused tests/test_release_check.py
```

- **分级与复测**：L0 `quick` 点名直接用例；L1 `focused` 做关联回归/必要变异、`retry-failed` 复测失败项；L2 `release` 做常规补丁验证（普通补丁默认 L2）；L3 `full` 须明确授权。环境修复只复测失败项和关联用例，原始失败保留、L1 不冒充 L3；同版再次全量须岳逐次明确批准。
- **pytest 参数红线**：独立 `--basetemp` 一个字不能省；单 run `-n` ≤6，**禁 `-n auto`**、**禁 `--dist load`**（默认 `-n 6 --dist loadfile`，聚焦/探针可用 `-n 0`）；多前场各用各的 `.tmp_pt_<批名>`。闸的范围按调用图算，不按「本批改了哪些文件」算。
- **引擎证据三连**（改 `drawcompiler.py`/`placement.py`/`pagecompiler.py` 之后）：`evidence/548P126/replay/replay.py` → `docs/verification/p07-inline-1222/refresh_provenance.py <repo_root>` → `test_620a_replay_engine_current` + `test_618_p126_provenance`（全 replayable 时应 7 passed）。注意：`refresh_provenance.py` 在任一 case `geometryEqual=False` 时按合同 exit 3 拒绝覆写；此时须按 618/620A 合同把 `PROVENANCE.md` 标 `not-replayable`、保留历史几何指纹、不改 `test_618` 断言掩盖，并在台账披露红项待岳裁定（例：本轮 `_rail_flag_seat` S-22 修复消除 P43 三处旧脚尖急折，本地已如此如实处理）。
- **在 dsh 里跑测试与蜂群测试**：pwsh 子进程受限令牌 ⇒ basetemp 只能落工作区；DSH 下全机 pytest 2 槽统一走主仓 `.boardwise_swarm/slots/pytest-slots`（或用 `BOARDWISE_TEST_SLOT_DIR` 指定共享目录，**不要给各 worktree 设不同 `BOARDWISE_HOME` 拆散全机槽**）；蜂群任务用 `python tools/swarm_task.py run-tests --mode focused <文件>` 跑允许级别。`tests/test_193_secrecy_hooks.py` 在本机会转 skip（环境项，不是代码回归）。
- **子代理纪律**：一批一个缺口 / 一个文件域，默认串行小批；整机全量并发槽只有 2；探针单进程；长命令带 timeout；交卷前收干净自己起的 daemon 与后台任务。派单必须写全六节（前因后果 / 树状态 / 文件域与禁触 / 交付与变异 / 纪律红线 / 预算与格式）。
- **证据与目录惯例**：长期依据 `evidence/<批号>/`，可重跑产物 `outputs/review/<批号>/`，一次性探针 `.tmp_<批号>/`；`evidence/`、`outputs/`、`.tmp_*` 默认 gitignore，**未跟踪/ignored 不等于可回收**。归档判据与移动确认见 [`docs/workspace-conventions.md`](workspace-conventions.md)。
- **变异验证 ≥2**：`cp` 备份 + `sha256` 还原，**禁用 `git checkout --`/`git restore`**（它拉回 HEAD，会把别人未提交的改动整个冲掉）；append 落盘后立刻 `grep -c` 独立计数防双执行。

## 还没定的（换会话 / 换 harness 时别自作主张）

- **E: 盘三项待岳拍板**：`E:\boardwise-sources-backup-20261015`（21MB，与 `blocklib/sources/` 逐字节冗余）、两个 mirror（10-15 历史清洗前旧历史的副本，共 85MB）、注册旧实验 worktree（均有未提交或独有证据）。**当前无安全回收项**，逐批归档裁定，不按旧写法直接 `git worktree remove`。
- **迁移方案 §5 的 Q1–Q14 全部待岳裁**：主代理载体（Web / Desktop / headless）、`DSH_HOME` 要不要做一次性 pnpm 重链、子代理模型接不接第三方网关、cron 怎么接、阶段 2 做哪几个 layer。方案里的【推断】不是裁决。
- **地网旗标降级的电源类问题待岳裁**：`_label_fallback` 现在只对 gnd 类改旗标；power 类（如 `HVDC`/`SEC_12V`）仍按 520E 落网络标签——岳的 520E 与 530A 两条裁定在这里冲突。
- **`origin` 的 URL 是不是改成 `XiangyuYue/boardwise`**：旧地址仍重定向，改了更干净，但这是仓库级改动，等岳发话。
- **后续开发方向与正式版节奏**：`v0.6.8` 正式版仍是 Latest，`v0.6.9-rc.2` 预发布已发；绘制方向已定为 **Agent 泛化**（独立 Agent 先画、`easyedatool` 仅作隔离 B 对照、撤销 R-B 底稿与 R-B/C 待选、旧四题只回归，详见 [`docs/draw-development-process.md`](draw-development-process.md) 与 [`tasks/draw-line.md`](../tasks/draw-line.md)），阶段任务由主代理按岳 2026-12-26「建立目标、按阶段完成」授权自主派子代理推进（阶段一 `draw-gen-s1` G01/G02/GOV1 在途、G03–G05 排队；引擎缺口、真机目标、正式盲测扩投、L3 全量与 push 仍按专项纪律逐次批准）；审查 R1–R5 中非协同必需项挂起待岳点名（见 [`tasks/SCHEDULE.md`](../tasks/SCHEDULE.md) 与 [`docs/roadmap.md`](roadmap.md) §2）。`0.6.9` 转正式版的时点、L3 全量授权、L4 评测授权、connector 是否 bump `0.6.5` 均由岳决定。
