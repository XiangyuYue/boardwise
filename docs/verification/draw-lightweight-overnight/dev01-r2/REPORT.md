# DRAW-DEV01-R2 报告 — DEV-01 在 LW6 引擎上精修（离线达标 / 真机受阻未验收）

> **验收状态：未验收（真机第 1 轮 `draw apply` 420s 超时，未产出原生渲染与 `applied` 回执；本代理按任务书 `③.4 立即止损，未再发起第 2 轮真机写，未做任何关工程/重载/Protel2/CUA）。**
> 离线准入与模型自检已全部达标（`proposal_r1.json`），可供主代理在宿主状态恢复正常后复用重跑。

## 1. 真机执行事实与受阻原文（不隐瞒）
- 执行命令（严格按任务书外层锁与 600s 命令超时）：
  `E:/boardwise/.venv/Scripts/python.exe E:/boardwise/tools/swarm_task.py lock-run --repo E:/boardwise --name bridge-real --timeout-seconds 300 --command-timeout-seconds 600 -- E:/boardwise/.venv/Scripts/python.exe E:/boardwise/.tmp_a_side/aa_verify/run_host_apply.py --case r1 --proposal <proposal> --circuit <circuit.json> --presentation <presentation.json> --profiles <profiles.json> --out-dir E:/boardwise/.tmp_a_side/lightweight_overnight/dev01_r2/r1`
  （调用方 `cp.spawnSync` `timeout=640000`，实际墙钟 **482s** 后子进程异常退出，`status=1`，外层 `bridge-real` 锁已随进程退出释放；未强杀、未 `taskkill`。）
- **R1 焦点与参考页保护**：`doc.list` 找到 `test v4`（`focused` 非 False，未触发 `r1_focus` 拒绝）；`p10ShaMatchesKnown = true`。本批落图前后参考页（`Schematic2/Schematic3/Schematic4/Schematic6`）磁盘 `.esch2` SHA-256 核对 **19 个文件，全部一致（refSame=true，差异 []）**。
- **`sch.doc.new` 异常**：返回 `rc=1`，但确实新建了 1 个页（`diffCount=1`），`pageUuid = efa448d577f873ed`（请求名 `AA Verify r1`，由宿主建在默认原理图下；按任务书流程预期为 `Schematic11`，本代理未手工指定页位置，建议主代理复核其父原理图）。`err` 原文：
  `boardwise bridge call: sch.doc.new failed [CONNECTOR_ERROR] created page efa448d577f873ed but could not focus it — refusing to draw on the wrong page`
- 脚本随后对该页做打开与空页检查，`emptyCheck` 未拒绝；`draw plan --agent-proposal --page efa448d577f873ed` **成功**：`rc=0, ok=true, outcome=planned, sec=23, adjustments=[]`。
- **`draw apply` 超时（非 `applied`）**：`draw apply` 超过 `run_host_apply.py` 内置的 420s 子进程超时，抛出 `subprocess.TimeoutExpired: ... draw apply ... --page efa448d577f873ed ... timed out after 420 seconds`；脚本未捕获该异常直接退出，故 `phase1_receipt.json` 中无 `steps.drawApply`、顶层 `ok=false`、无 `liveAgentAdjustedRefine`、`move_*` 文件数 **0**、`apply_render.png` 与 `apply_result.json` **均未生成**。
- **给主代理的风险提示**：
  1. 新页 `efa448d577f873ed` 在超时前可能已被宿主部分写入图元（本地 CLI 超时不等于宿主侧异步动作全部回滚），**切勿将其当作干净可用页，也不要与旧 P13（`922ce90683e3908e`）混淆**。是否保留/清理由主代理按纪律报岳处置（本代理未做任何页面删除）。
  2. `sch.doc.new` 报「无法聚焦新页」且 `draw apply` 挂起 420s，提示宿主 GUI 焦点/模态或 connector 响应异常。建议主代理先检查宿主状态与残留进程后再复跑。本代理未重启立创、未重启 daemon、未做 CUA。
- 目录内 `best_plan.json` / `best_layout.json` / `best_receipt.json` 如实取自第 1 轮真机目录 `E:/boardwise/.tmp_a_side/lightweight_overnight/dev01_r2/r1`（行内路径见原文）：前两者为 live `draw plan` 产物（`plan.ok=True、`adjustments=[]），非 `draw apply` 成功产物；**`best_native.png` 因未产出真机原生渲染而按实留缺，绝不拿旧 P13 图冒充**。离线官方 CLI 原版 plan/layout/sum 在 `E:/boardwise/.tmp_a_side/lightweight_overnight/dev01_r2/work/final_r1_offline/`。

## 2. 电路精确拓扑核对
- `VBUS`：`J1.A4B9, J1.B4A9, D1.1, U2.5, TP1.1, U1.5, R3.1, R4.1`；`GND`：`J1.A1B12, J1.B1A12, J1.1–J1.4, R1.2, R2.2, D1.2, U2.2, U1.2, J2.4, J3.2, LED1.2`；`5V_OUT`：`U1.1, J2.3, J3.1, R5.1, TP2.1`。
- `CC1`：`J1.A5, R1.1, U2.1, U2.6`；`CC2`：`J1.B5, R2.1, U2.3, U2.4`；`EN`：`U1.4, R3.2, J2.1`；`PG`：`U1.3, R4.2, J2.2`；`LED_A`：`R5.2, LED1.1`（`R5.1` 接 `5V_OUT`、`LED1.2` 接 `GND`）。
- 离线官方规划 `ok=true` 且 `netlist-partition-mismatch` 为 0，模型逐网分区与源电路一致；真机 Protel2 逐脚终验因未落图成功**未做**，留待主代理复跑干净新页后执行。

## 3. 离线准入读数（官方 CLI `draw plan --agent-proposal`）
- 环境：`PYTHONPATH=E:\boardwise\.tmp_wt\draw_dev01_r2\src;E:\boardwise\.tmp_wt\draw_dev01_r2`（已断言 `boardwise.__file__` 含 `draw_dev01_r2`）、`BOARDWISE_NO_AUTO_DAEMON=1`，`--page-box 0,0,1170,825`。
- 读数（`offline_admission_r1.json`）：`rc=0`、`sum.ok=true`、`outcome="planned"`、`layout.labels` 长度 **0**、5 硬 `hard_violations` 数 **0**、`detour-last-resort` **0**、座位调整 **0**、`detour-relaxed` **0**。真机 live `draw plan` 同样 `ok=true / adjustments=[]`。

## 4. P13 vs 本轮离线提案指标对比与四项精修落实
| 指标 | P13（R1 第 2 轮 `922ce90683e3908e`） | 本轮离线 `proposal_r1.json`（官方 CLI layout 实测） |
| --- | --- | --- |
| 准入 `ok` / `labels` / 5 硬 / `detour-last-resort` | `true` / 0 / 0 / 0 | `true` / 0 / 0 / 0 |
| 座位调整 | 0 | 0 |
| 总铜线长 | 1465 | **1380.0** |
| `CC1` / `CC2` 线长 | 310 / 350 | **325.0 / 425.0** |
| `EN` 线长 | 400（高空大矩形桥） | **245.0**（降 38.8%） |
| `PG` 线长 | 130 | **125.0**（≤160） |
| `LED_A` 线长 | 25 | **25.0**（竖直直连） |
| 旗总数（5V_OUT / GND / VBUS） | 26（5 / 13 / 8） | 26（5 / 13 / 8） |
| 位号框被线穿（按 P13 宿主位号框实测偏移复算） | `U51` 被穿 13 单位（`lint` 1 ERROR） | **0（refCross=0）**（模型旗名框内部计数 1，真机 `lint` 未跑到） |

四项精修落实（均为**离线层面达成，真机 PNG 未验收**）：
1. **下拉成对正地**：`R1` (270,510)、`R2` (290,405) 均 `rotation=270, mirror=false`（`pin1` 在上接 CC、`pin2` 在下接 GND）；`R1.1` 向上接上方 CC1 线、`R2.1` 向上接 CC2 线，底部 `R.2` 直接挂 **`rotation=0` 正立地旗**（模型旗锚 `(270,490)`、`(290,385)`，字形在引脚尖端下方），不再出现倒悬地旗。
2. **缩短 EN/PG**：`U1` `rot=180`（`IN` 左下朝 VBUS、`OUT` 右下同高度输出）；`R3` 贴近 `U1.4` 左上 (570,525) `rot=270`；`R4` 改 `rot=90` 挂在 PG 线下方 (705,445)，避免 PG riser 把 EN 顶成高空桥。`EN=245`、`PG=125`，`U1`/`U2` 位号框 0 穿线。
3. **旗名与测试点**：`TP1` (450,440) `rot=180` 紧贴 `D1` TVS 支路 (495,415)；`TP2` (875,480) `rot=180` 贴 `J3` 的 `5V_OUT` 侧且把短抽头留在 `J3` 位号框左侧之外（消除了离线 `5V_OUT` 穿 `J3` 位号框问题）。残余：模型估算旗名框与 `J3` 位号框右端仍有约 3.9 单位估算擦碰（`offline_micro_summary.json` 中 `badFR` 记录；估算框宽大于实际字面，须原生 PNG 复核）；`U1.2` GND 小旗为水平向（GND 无旗名文字，`lint` 仅 INFO）。
4. **参数值可见性**：`R1/R2/R3/R4/R5`（`5.1kΩ/10kΩ/1kΩ`）全部 `valueVisible=true`；另 `D1`（`SMBJ5.0A`）为 true。`valueVisible=false`：长型号连接器 `J1/J2/J3`（按任务书允许）、长 IC 型号 `U1(WS4612EDA-5/TR)/U2(USBLC6-2SC6)`（防型号串压旗区）、`TP1/TP2`（值为中文长串 `TP-红色测试点`）、`LED1`（`KT-0603R`，保竖直指示灯支路紧凑）。电阻值在宿主上的精确渲染位置未经本轮 PNG 验证，复跑后须亲看核对。

## 5. 探索记录与关键机制发现（未改引擎）
- 单进程串行离线评估 60+ 组座位组合，工作目录在 `E:/boardwise/.tmp_a_side/lightweight_overnight/dev01_r2/work/`（`off1`–`off4`、`final_r1_offline` 等）。
- 机制发现：① `profiles.json` 的 `texts` 为空 ⇒ `layout.texts` 恒空，LW6 `_al_nudge_text_crossings` 只避让旗名 `row` 框、不避让宿主位号框；② `U2/U1` 位号框在宿主紧贴本体左上顶边，恰与默认本体上方最短外拱同高，须靠种子树干高度避开；③ `cluster-flags` 若旗为 `poly=None` 直贴尖端（0 stub），同簇其它脚常退回单脚旗，有短 stub 时更易共簇。

## 6. 纪律与安全声明
- 只读 `s2_r0` 下点名 3 个 JSON，未列目录、未读其它文件；未碰 `easyedatool` 或 B 侧目录。
- 未改 `src/**`、`tests/**`、`contracts/**`、`AGENTS.md`、SKILL；未跑 pytest；worktree 内只写白名单目录 `docs/verification/draw-lightweight-overnight/dev01-r2`，临时文件全部在 worktree 外。
- 只写 V4 `test v4` 下新建空白页，从未打开/修改/删除参考页 `Schematic2/3/4/6` 或已有测试页（含旧 P13 `922ce90683e3908e`）；参考页磁盘 SHA 前后一致。
- 未重启立创 GUI、未拉起 `lceda-pro.exe`、未用 `boardwise lceda`、未 `taskkill`、未 `sys.set_document_source`、未做任何 CUA 或关工程/重开/Protel2 终验。
