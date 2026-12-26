# LW6-NUDGE：一端锚点引线穿字柔性平移（纯离线验证）

## 1. 改动摘要
- 文件：`src/boardwise/engines/agentadjusted.py`（仅改 `_al_nudge_text_crossings`，+153/−2 行，含 docstring 1 行更新；不触碰 `ok`、`_al_gate_violations_split`、`hard_list` 或任何拒图判定）、`docs/draw-agent-assets.md`（`agent-adjusted` 条目与机制 ③ 原位同步）。
- 机制：在原有「两端非锚点内部桥接段平移」循环之后，新增第二阶段锚点固定引线避让（共享外层 `snapshot` 与 `except Exception` 全量回滚）：
  - 准入：段严格水平/竖直、长度 ≥15、`_al_clip_chord(a,b,tb) > 2.0` 穿至少一个 `tboxes`（沿用同一 `tboxes`/`poly_crossings` 构造）；两端恰好一端为该网引脚尖端或旗锚点（`P_fix`），另一端 `P_free` 不属于任何 pin tip/旗锚点，且去掉本段后 `P_free` 仍落在同网其余线段上。
  - 候选：`delta ∈ (5,-5,10,-10,15,-15,20,-20)` 得 `pf = P_free'`；引脚端沿 `u_out = _al_pin_out` 走 `L0 ∈ (10,15,20,22,25)` 出脚短线，经两种 L 拐角/直连至 `pf`，或经 `pf` 回接原自由端 `P_free` 的小 Z 绕行；旗端用短正交 L/Z 与回接折线并把 `flag_info` 下标作 `own_flag_index` 传给 `segment_problems`。
  - 验收（全过才提交，否则恢复 `ctx.segments[idx] = orig_seg` 试下一候选）：`_al_compress` 后每对相邻点严格正交非零；链长 ≤ `|P_fix - P_free'|` 曼哈顿距离 + 20；临时替换 `ctx.segments[idx]` 后 `segment_problems` 返回空表；`_al_protected_partition` 对该网全部 pin tips + flag anchors 分区前后完全一致；全局 `poly_crossings` 严格小于本段替换前。
  - 预算：第二阶段最多 20 条准入穿字段、独立 `_al_time.monotonic()` 预算 ≤0.8s 且不超 `ctx.deadline`；结束后照常 `_al_finalize_segments_graph`，写软 note `text-nudge: reduced N text crossings`（两阶段总减少量）与 `lead-nudge: reduced M text crossings`。

## 2. 输入路径核对说明
- DEV-02 `circuit.json` 位于 `E:/boardwise/.tmp_a_side/s2_r1/A/DEV-02/stages/01-intent/circuit.json`；简报同目录下的 `presentation_p3_sp_pinGap.json` 与 `profiles.json` 实测 `Test-Path=False`，实际位于 `E:/boardwise/.tmp_a_side/s2_r1/A/DEV-02/stages/presentation_p3_sp_pinGap.json` 与 `.../stages/profiles.json`（仅搜索 `s2_r1` 定位，未读其它文件内容）。
- DEV-01 严格只读 `E:/boardwise/.tmp_a_side/s2_r0/A/DEV-01/stages/r00_spec/{circuit.json,presentation.json,profiles.json}` 三件套，未触碰 `s2_r0` 下任何其它文件/目录。
- `plan_agent_adjusted_layout` 参数：`page_box=(0,0,1170,825)`、`search_radius=80.0`、`keepouts` 默认空（与 CLI 默认一致）；加载器复用 `cli.py` 的 `CircuitSpec.load` / `PresentationSpec.load` / `drawapply.load_library`。

## 3. Before → After 实测指标

| Case | ok (前→后) | rawSegSum (前→后, 涨幅) | 段数 segCount (前→后) | 共线重叠对 (前→后) | 几何穿字对数 (前→后, 减少) | 独立 UF 分区等价 | nudge 耗时 (前→后, s) | 整页规划墙钟 (前→后, s) |
|---|---|---|---|---|---|---|---|---|
| dev02_r4 | true → true | 1190 → 1230 (+3.361%) | 49 → 51 | 0 → 0 | 1 → 0 (减 1) | true | 0.0109 → 0.255 | 18.4374 → 19.172 |
| dev02_r2 | true → true | 1250 → 1290 (+3.2%) | 47 → 49 | 0 → 0 | 1 → 0 (减 1) | true | 0.0089 → 0.1277 | 6.7778 → 6.7856 |
| dev01_r1 | true → true | 1465 → 1495 (+2.048%) | 46 → 51 | 0 → 0 | 2 → 0 (减 2) | true | 0.0023 → 0.0309 | 9.5584 → 9.4085 |

- 几何穿字对数口径：`reference`/`value` `bbox` 内缩 1.0（同 `_al_nudge_text_crossings` 的 `tboxes`）+ 旗 `row` 框，对每个输出 `layout.segments` 子边统计 `_al_clip_chord(a,b,tb) > 2.0` 配对数；三案基线残余穿字全部清零。
- 独立 UF：在 `smoke.py` 内独立实现并查集（不调用引擎 UF），仅从输出 `layout.segments` 重建各网铜线连通并对每网 `pin tips + flag anchors` 求分区，before 与 after 分区逐网完全相等（`ufEquivalent=True`）；锚点连通语义未被改变。
- 墙钟说明：基线整页规划本身在 3 案分别为 18.44s / 6.78s / 9.56s（`_AL_TIME_BUDGET=42s`，大头在布线/旗位搜索，非 nudge），本次 `_al_nudge_text_crossings` 总耗时仅 0.03–0.26s（第二阶段远低于 0.8s 预算），after 整页墙钟 19.17 / 6.79 / 9.41s，nudge 自身增量 ≤0.25s（总墙钟差主要受同机并行任务负载波动影响，基线重跑在 18.37–18.97s 波动）。

## 4. CLI 与文档测试
- 离线 CLI（`BOARDWISE_NO_AUTO_DAEMON=1`，`PYTHONPATH=<wt>\src;<wt>`）：`python -X utf8 -m boardwise.cli draw plan --agent-proposal .../dev02-r4/proposal_r2.json --circuit .../circuit.json --presentation .../stages/presentation_p3_sp_pinGap.json --profiles .../stages/profiles.json --page-box 0,0,1170,825 -o .tmp_lw6n/cli_plan.json --out-layout .tmp_lw6n/cli_layout.json --json .tmp_lw6n/cli_sum.json` → **exit 0**，`cli_sum.json` 中 `ok=True, exitCode=0, outcome=planned`，notes 含 `text-nudge: reduced 2 text crossings` 与 `lead-nudge: reduced 1 text crossings`，`agent_direct_plan` 直译 51 wires / 19 flags 成功。
- 文档测试：`E:/boardwise/.venv/Scripts/python.exe tools/swarm_task.py run-tests --repo E:/boardwise/.tmp_wt/lw6_nudge --mode quick tests/test_doc_claims.py` → **exit 0，`121 passed, 2 skipped in 4.76s`**（L0 quick）。

## 5. 残余风险
- 模型 `ctx.texts` 与旗 `row` 框和立创原生位号/旗名印刷框的位置与尺寸可能略有差异；本次只保证离线模型穿字配对清零与电气/几何安全门不回归。
- 第二阶段只覆盖短 L/小 Z（回接 `P_free`）正交绕行；被异物铜线/glyph 围死的个别引线仍可能保留穿字（零新增拒图优先，留待后续或布局提案调整）。旗锚点分支已实现并与引脚分支共用同一验收链，但本批 3 个离线 case 的残余穿字固定端均为引脚尖端，旗锚点分支未在这 3 案触发实际提交。
- 未跑真机 `draw lint` / Protel2 / 原生 PNG（纯离线批次，禁 bridge）；由主代理在真机页 P13（`922ce90683e3908e`）验收 `U51` 穿线是否消除与逐脚网表一致性。
