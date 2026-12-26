# LW4-SEG — 同网碎线清理、旗标三遍防叠框与有界文字避让报告

- Worktree：`E:\boardwise\.tmp_wt\lw4_seg`，分支 `task/lw4-seg`，基线 `9fdc614144d3caecac0b0f11b507362da66474b8`。
- 修改文件：`src/boardwise/engines/agentadjusted.py`（三项机制全部在规划器内部原地软改进）、`docs/draw-agent-assets.md` §5.1 原位同步、本目录跟踪证据 `metrics.json` / `conn_equiv.json` / `REPORT.md`。
- 纯离线验证（`BOARDWISE_NO_AUTO_DAEMON=1`，未触碰 bridge/daemon/立创 GUI，未改 `tests/**`）。

## 1. 实现机制（零新增拒图）

1. **改动 A：同网线去重合并 `_al_finalize_segments_graph(ctx)` / `_al_clean_net_segments`**（在 `_al_build_layout` 最开头调用，`ctx.segments` 原地替换后再执行 `_al_compute_junctions(ctx)` 与 `_al_rd.check`）：
   - 收集该网全部折线顶点与保护锚点 `protected`（该网 `pin tips` ∪ `flag anchors` ∪ `extra_junctions` 该网点 ∪ `labels` 锚点），把正交子边在所有内部切点处切成原子水平/竖直边并以规范化 `(min_pt, max_pt)` 存入 `set` 去重；非正交/退化边或空结果直接返回原段不动。
   - 非标签网络反复删除坐标不在 `protected` 的度 1 悬挂边；有 `ctx.labels` 的网络跳过枝尾剪枝以免剪掉标签引线。
   - 仅对不在 `protected` 且度恰为 2 的非反向共线顶点（路径向量 `(v-u)` 与 `(w-v)` 叉积≈0、点积>0，不跨 90° 拐角也不跨折返点）合并为极大直线段，因此 T/X 接点（度≥3）保留为段端点，且同网任意两段不再共线重叠。
   - 连通等价硬保护 `_al_protected_partition`（按 `protected` 点序位返回连通分组，避免 UF 内部编号漂移）：清理前原始折线与清理后新段上的 `protected` 连通分区不完全相等或抛异常即回退该网原段并记 `segment-clean-skip: <net>`；成功记 `segment-clean: removed N redundant sub-segments` 到 `ctx.detour_notes`（进入 `layout.notes` / `result.notes`）。
2. **改动 B：电源旗位三遍制防叠框 `_al_flag_box_conflicts` + `_al_place_flag_for_pin` 内 `_search_flags(mode)`**：
   - 原直贴候选 + routed-lead fallback 完整逻辑只保留一份 `_search_flags(mode)`，外层循环 `('clean', 'glyph_only', 'original')`；每 mode 失败回滚 `ctx.segments` / `ctx.power_symbols` / `ctx.flag_info` 到该 mode 起点切片。
   - 候选 append 后用 `ctx.flag_info[:-1]` 排除自身检查 `_al_flag_box_conflicts`：`clean` 查 glyph 重叠面积>2、glyph 压本体>4、row–row 间距 `<1.0`、row 与已有 glyph 重叠>0.5、已有 row 与本 glyph 重叠>0.5；`glyph_only` 只查前两项 glyph 条件；`original` 恒 False。`original` 兜底保证原本能放的旗仍能放；`_al_flag_box_conflicts` 在 `mode='original'` 时不加任何新限制。
   - 预算保持原 `tried < 40` / `ctx.deadline` 检查，外层在每 mode 失败后检查 `ctx.deadline` 到期即停，不让三遍制拉长单 pin 超时。
3. **改动 C：局部桥接平移避让 `_al_nudge_text_crossings(ctx)`**（在 A 之后、`_al_compute_junctions` 之前执行）：
   - 保护框 `tboxes` = `reference`/`value` `bbox` 内缩 1.0（宽高≥2）∪ 所有非空旗 `row` 框。
   - 只处理长度≥20、两端点均非该网引脚尖端/旗锚点（容差 0.01）且移除该段后两端仍落在同网其余铜线上的内部直桥接段；尝试 `delta ∈ (5,-5,10,-10,15,-15,20,-20)` 垂直平移，用 L 短腿拼成单条 `_al_compress` 折线，逐对相邻点严格正交非零、链长增量≤20、`ctx.segment_problems` 无问题、`_al_protected_partition` 锚点连通等价、且该链穿 `tboxes` 配对数严格下降才提交。
   - 上限 30 个候选段、累计 ≤1.0s 且不超 `ctx.deadline`；结束再跑一次 A 去重合并；任何异常恢复 `ctx.segments` 快照；最终穿字总数若反升则整体回滚，否则记 `text-nudge: reduced N text crossings`。

## 2. 轻量验证指标（`plan_agent_adjusted_layout`）

输入（与 CLI `draw plan --agent-proposal` 同一加载函数 `CircuitSpec.load` / `PresentationSpec.load` / `drawapply.load_library`）：
- `circuit`：`E:/boardwise/.tmp_a_side/s2_r1/A/DEV-02/stages/01-intent/circuit.json`
- `presentation`：`E:/boardwise/.tmp_a_side/s2_r1/A/DEV-02/stages/presentation_p3_sp_pinGap.json`（任务书所述 `presentation_p3_sp_pinGap.json` 实测位于 `stages/` 而非 `stages/01-intent/`）
- `profiles`：`E:/boardwise/.tmp_a_side/s2_r1/A/DEV-02/stages/profiles.json`
- `page_box=(0,0,1170,825)`，`keepouts` 取 `cli._draw_title_block_keepout(page_box, {}, [])`（与 CLI `--page-box` 一致）；`search_radius=80.0`。
- Case 1：`<wt>/docs/verification/draw-lightweight-overnight/dev02/proposal_r1.json`；Case 2：`E:/boardwise/.tmp_aa_verify/lw1_compact_prop.json`（两份提案在本电路上规划出的基线几何完全相同）。

基线脚本 `<wt>/.tmp_lw4_seg/smoke.py` 在改代码前跑出 `.tmp_lw4_seg/before.json`（当时 Case1 wall 4.895s、Case2 2.547s），改后用同一脚本跑出 `.tmp_lw4_seg/after.json`（Case1 2.972s、Case2 3.333s）。另用独立脚本同时加载 `.orig` 原模块与现模块同轮对比（含纯位号/值穿字与旗名穿字拆分），读数如下（完整数值见跟踪的 `metrics.json`）：

| 指标 | Case 1 before | Case 1 after | Case 2 before | Case 2 after |
|---|---|---|---|---|
| `ok` / `refusal_reason` | True / `''` | True / `''` | True / `''` | True / `''` |
| 规划墙钟（独立同轮对比，秒） | 2.209 | 3.119（<10s） | 2.451 | 3.280（<10s） |
| `segCount`（`layout.segments` 条数） | 41 | 53 | 41 | 53 |
| `subEdgeCount` | 59 | 53 | 59 | 53 |
| `rawSegSum`（子边总长） | 1525.0 | 1535.0（+10，+0.66%） | 1525.0 | 1535.0 |
| `maxPolyLen`（最长单条折线） | 215.0 | 130.0 | 215.0 | 130.0 |
| `bendCount`（段内折角数，压缩后中间顶点） | 18 | 0 | 18 | 0 |
| **同网共线重叠段对数**（`_al_collinear_overlap > 1e-3`） | 4 | **0** | 4 | **0** |
| 旗 `row`–`row` 面积重叠对 | 1 | **0** | 1 | **0** |
| 旗 `row`–`row` 间距 `<1.0` 对 | 2 | 1 | 2 | 1 |
| 旗 `row`–`glyph` 重叠对（双向） | 3 | 1 | 3 | 1 |
| 穿 `reference`/`value` 框对数（内缩1、弦长>2） | 6 | 6（未增加） | 6 | 6（未增加） |
| 穿旗 `row` 名框对数（弦长>2） | 2 | **0** | 2 | **0** |
| **穿字合计配对数**（位号/值+旗名） | 8 | **6**（减少 2） | 8 | **6**（减少 2） |
| **锚点连通分区等价 `partEq`**（独立几何并查集核对全部 62 个锚点：43 引脚尖端+19 旗锚点） | — | **True** | — | **True** |

notes 原文（两案相同）：`segment-clean: removed 12 redundant sub-segments`（初次清理）、`segment-clean: removed 2 redundant sub-segments`（穿字平移后再清理）、`text-nudge: reduced 2 text crossings`（C 自身净减少 2 处保护框交叉；A 合并后原来非内缩框的弦长变化另消除了旗名穿线等，使总穿字由 8 降至 6）。无任何 `segment-clean-skip`。

## 3. 离线 CLI `draw plan --agent-proposal` 实测

命令（`PYTHONPATH` 指向本 worktree 的 `src` 与根，`BOARDWISE_NO_AUTO_DAEMON=1`）：
```
E:/boardwise/.venv/Scripts/python.exe -X utf8 -m boardwise.cli draw plan \
  --agent-proposal docs/verification/draw-lightweight-overnight/dev02/proposal_r1.json \
  --circuit E:/boardwise/.tmp_a_side/s2_r1/A/DEV-02/stages/01-intent/circuit.json \
  --presentation E:/boardwise/.tmp_a_side/s2_r1/A/DEV-02/stages/presentation_p3_sp_pinGap.json \
  --profiles E:/boardwise/.tmp_a_side/s2_r1/A/DEV-02/stages/profiles.json \
  --page-box 0,0,1170,825 -o .tmp_lw4_seg/plan.json --out-layout .tmp_lw4_seg/layout.json --json .tmp_lw4_seg/sum.json
```
- `exit 0`；`sum.json`：`ok=true, outcome='planned', reason='', exitCode=0`。
- `plan.json` 中 `plan.change.wires` 共 **53** 条（与清理后 53 条直线段 1:1 直译，字段 `net/points/fromPin/purpose` 正常），`plan.change.flags` **19** 条，`plan.change.parts` **14** 件，证明 `drawapply.agent_direct_plan` 直译清理后的 `layout.segments` 正常。

## 4. 唯一 pytest（`swarm_task.py run-tests`）

命令：`E:/boardwise/.venv/Scripts/python.exe tools/swarm_task.py run-tests --repo E:/boardwise/.tmp_wt/lw4_seg --mode quick tests/test_doc_claims.py`（exit 0）：
```
121 passed, 2 skipped in 4.42s
L0 quick passed  5.32s  E:\boardwise\.tmp_wt\lw4_seg\.tmp_release_checks\v0.6.9-rc.3\quick-0a397d9361\result.json
```

## 5. 残余风险与未做项

1. 本批按任务书只做离线验证，**未做立创真机落图、Protel2 逐脚重载核对与原生 PNG 视觉自审**；合入/交付前须按 AGENTS.md §0.4 在 `test v4` 完成真机闭环。
2. `row`–`glyph` 重叠仍有 1 对（基线 3 对，已严格下降）：`clean` 与 `glyph_only` 在该位置未找到更优空位，按设计回退 `original` 以保证 100% 不拒图、不新增 unroutable。
3. 纯 `reference`/`value` 穿字仍为 6 对（与基线持平，未恶化）：这 6 处位于直接连引脚/旗锚点的引线或首末段，C 按契约刻意不平移引脚/旗端段以免拉脱引脚；旗名框穿线（2 处）已全部消除。
4. 图论清理在 T 接点切开后以共享端点连接（`_al_compute_junctions` 只统计端点落在其它段内部的点，故 `junctionCount` 由 4 变 0）；同网共线重叠已清零。宿主 T 接结点显示与电气连通最终以真机重载后 Protel2 逐脚核对为准。
5. `segment-clean` 在初次 A 与 C 后再清理各写一条 note（本例 12 与 2），总数合计 14 条冗余子段被去除；线总长仅 +10（C 的两次短桥接平移绕角），无大回环。
