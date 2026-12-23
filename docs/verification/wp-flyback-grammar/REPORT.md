# WP-FG: flyback 正路关系修复与旗引线无座归因（A 落地、B 按停止线交接）

- 分支 / worktree: `task/wp-flyback-grammar` @ `E:/boardwise/.tmp_wt/wp-flyback-grammar`（纯离线，`BOARDWISE_NO_AUTO_DAEMON=1`，未触碰 bridge/真机）。
- 基线 `base_sha`: `61cd8d48b413eac3f7e56720f83de0ff68d84a51`；原始 `drawcompiler.py` SHA-256: `AC1A9F78F03AF73C0E79993D9580F799F0A6E77E2C79252D8F624915CA3BFD08`；最终提交 `drawcompiler.py` SHA-256: `E7E7FF030AE7A5CA38D0E241E220365EEC738505E18046C4AF5147E0EA20EE5D`。
- 改动文件仅限白名单：`src/boardwise/engines/drawcompiler.py`、`tests/test_wp_flyback_grammar.py`、本报告。阈值/净空/字距/页边距/budget 常量赋值 diff 为 0（机器断言通过），未改网表，未改任何既有测试。

## 1. 阻塞点 A 根因（证据推翻「`_relation_failures` 拼点不一致」假设）

1. `_relation_failures` 本身不另拼点：它调 `_relation_violations`（内部用 `_points_for_relation` → `placement.relation_points_between`）并打印返回的 `points`。埋点确认 `left-of(R8, U4)` 的 `pts == base_points`（`((210,435),(210,510))`，即两个 origin），`point_override` 未触发、`_order_across_its_pad` 未触发（`_pair_bands=False`）。原文括号里的 `(265,515)` 是 `_pin_side_note` 计算的 U4.1 引脚位置（解释性文字），不是被测点对。
2. 同 x 的真因是 **R8 与 U4 被摆在了同一列**（`origin_x` 都是 `210`），且 placement 的修复器修不动同列：`placement.py` `_repair_delta` 对 `left-of` 同列算出精确位移 `delta = -slack = -2.5`（`grid=5, slack=2.5`），随后 `round(delta / grid)` 银行家舍入得 `round(±0.5) == 0` → `snapped=(0.0,0.0)` → 返回 `None`（不生成任何修复候选），而 `relation_miss` 此时为 `2.5`（软代价极小），`pl.place` 与构造梯子都会留下同列 origin 给硬闸 `_relation_failures` 拒掉。
3. 附带发现 `_place_chain_and_shelf`（9490–9521）在 `aligned_parts` 文字腾挪后、页锚平移后直接以 `_relation_failures` 拒梯级（9 次关系失败中 8 次来自这里、1 次来自 `_topology_placement` 6046）。

### A 修复（已落源码，白名单内）

- 新增 `_relation_failure_sigs` 与 `_repair_relation_origins`（紧邻 `_relation_failures` 上方），并在 `_place_chain_and_shelf`（`conflict = _relation_failures(ctx, placed)` 前）与 `_topology_placement`（`conflict = _relation_failures(ctx, answer)` 前）各调一次。
- 仅做整格 `grid` 整数倍的单件平移候选（步长 1/2/4/8/16 格、四方向，锁定件不动），且仅当同时满足才接受：① 坏关系签名集合**严格子集**缩小（绝不打破任何原本满足的关系）；② 所有零件 `_part_box` 两两不重叠；③ 所有绑定 plan（series/panel/service）`mismatches` 为空。`_relation_holds` 与阈值未改。

## 2. 阻塞点 B 根因（已完整归因；源码改动因撞 `wire-through-body` 按停止线回退）

1. 真实失败出处不是 `_rail_flag_seat`（29277），而是 `_flag_on_pin_refusal`（29045 起），由外层 wire 旗座函数在 31163 调 `_flag_pin_lead` 得 `lead=None` 后于 31180 返回。
2. `_flag_pin_lead` 的 `refusals` set 钩子实测为 **`ref=[]`（空）**，`crossings` 也是空（`cross=0`）。`rejects` 只在 `ruler` 失败时记 `wire`，而候选根本没走到 `fits`/`lead_ok` 就被 `_flag_anchor` 的 `span1`/`span2`/vertex 与 `room` 拒光。
3. shadow ladder 逐档拒因分布（存 `.tmp_wpf/probe3.json`、`probe4.json`、`cap_flag.json`）：
   - `R10.2`（`PGND`）在 `(305,255)`，escape `(1,0)`：四方向 `span1` 全撞同一个框 `(296.5, 244.5, 313.5, 255.5)`（`bodies[0]`/`solids` 里的邻件本体框）。该框顶边 `y=255.5` 把引脚点 `(305,255)` 包进框内 0.5 单位；`_span_free` 对 `boxes` 用 `_segment_hits_box`（不豁免起点所在框），使从该点出发的任何线段在 `t=0` 起就有正长度落在框内 → 四个方向 `span1` 全灭（`dir=(0,1)` 的 `3_span1: 3` 仅因此框被拒）。
   - 原型 B（`span1` 豁免包含 `point` 的框）下，`R10.2` 沿 `(0,1)` `L=10` 到 anchor `(305,265)` 的候选实测零阻挡（`hits=[]`、`ruler=True`、`_lead_crossing=None`、`_vertex_clear=True`），单点几何可出座。
   - `C13.2`（`SEC_GND`）在 `(220,560)`，escape `(0,-1)`：正下方 `(215,525,224.54,535)` 是 Q1 的 reference 文字框、`(215,515,232.08,525)` 是 Q1 value 文字框，上方有 C13 自身本体/相邻 C5/R3 文字行；`blocked` 中命中字框/引线包络的点经核实**全部是外网引脚**（R3.2 `CLAMP_B`、Q1.2 `SW`、C5.1 `CLAMP`、R15.1 `CLAMP_B`），不是本网铜点混入 `blocked`。在带 A 修复的拓扑搜索变体上（40s/75s 诊断），`C13.2` 仍作为剩余旗座阻塞出现（见第 4 节）。

### B 原型测试读数与为何回退（停止交接）

- 原型 B（`span1` 豁免含 `point` 的框）在新测试上的表现曾完整跑通：基线 T-B 正测红（`AssertionError: flag lead must leave a pad that sits inside a start box`）+ 负控绿；加原型 B 后 4 测试全绿；M-B（还原 `span1` 用原 `boxes`）使 T-B 正测红（`1 failed, 3 passed`）；M-NEG-B（`_span_free` 跳过 `boxes` 循环）使 T-B 负控红（`1 failed, 3 passed`）。这组 T-B 测试函数保存在本地 `.tmp_wpf` 日志与历史中，**未随未闭合的 B 源码提交进 `tests/`**（不在未闭合源码上留红测试）。
- **回退原因**：`tests/test_053b_drawcompiler.py` 出现 1 条**新引入红**（非基线红）：
  - 改后（A+B 初版）：`1 failed, 98 passed, 1 skipped in 65.63s`（失败 nodeid `tests/test_053b_drawcompiler.py::test_a_roles_other_pins_are_wired_as_one_node_and_nc_is_the_exception`）。
  - 基线（原字节对照复跑）：`98 passed, 2 skipped in 67.47s`。该用例原本因旗闸拒而 skip；B 豁免让它取消 skip 改走了另一条路，结果编译在可读性硬闸报 `wire-through-body`（`segments[5]` 穿过 `parts[U1]` body `[144.5, 644.5, 185.5, 715.5]`），不匹配 helper 的旗闸 skip 条件而失败。说明「豁免起点所在框」若不限定到不穿越本体包围盒的精确场景，会让引线穿过零件本体触发 `wire-through-body`。
  - 尝试收紧为「仅当 `point` 距最近面 ≤1 单位且 `direction` 沿该面外法向直出才豁免」（`_start_box_exit_graze`）后，单 nodeid `run-tests --mode quick` 仍 `1 failed in 3.86s`（`L0 quick failed`），仍未恢复基线。按任务书「新引入红必须修到全绿或停止交接」与 SOP 停止线，**立即停止 B 继续试错、完整回退 B 源码与 T-B 提交项**，只保留独立全绿的 A 修复。
- B 下一批最小建议（供 Lead 参考，不在本批实施）：B 的正确边界不是泛豁免 `span1`，而是先让 placement/旗座避免把引脚点放进邻件 `_body_box`（R10.2 与邻件本体仅差 0.5 单位擦边），或在引线出口几何上同时核对 `readability` 所用的 `_part_box` 不穿本体（并用现成的 T-B 正负控夹具钉住）。

## 3. 最终提交代码（A-only）的测试与变异实测

改源码前基线红（`ORIG_MATCH=True` 原字节上 `run-tests --mode focused tests/test_wp_flyback_grammar.py`）：`2 failed, 2 passed in 0.21s`；T-A 红原文 `AssertionError: _repair_relation_origins is missing (alignment gap unrepaired)`、原型 T-B 红原文 `AssertionError: flag lead must leave a pad that sits inside a start box`，两条负控在基线均绿。

最终 A-only 字节（SHA-256 `E7E7FF030AE7A5CA38D0E241E220365EEC738505E18046C4AF5147E0EA20EE5D`）上的 `run-tests` 汇总行：
- `FINAL_REG_tests/test_547_shared_branch_nets.py`：rc=0，`13 passed in 0.17s`；`L1 focused passed  0.69s  E:\boardwise\.tmp_wt\wp-flyback-grammar\.tmp_release_checks\v0.6.9-rc.3\focused-1c12d74509\result.json`
- `FINAL_REG_tests/test_098_ic_periphery.py`：rc=0，`57 passed in 23.21s`；`L1 focused passed  23.82s  E:\boardwise\.tmp_wt\wp-flyback-grammar\.tmp_release_checks\v0.6.9-rc.3\focused-b5584db160\result.json`
- `FINAL_REG_tests/test_548p107_signal_endpoints.py`：rc=0，`4 passed in 0.13s`；`L1 focused passed  0.66s  E:\boardwise\.tmp_wt\wp-flyback-grammar\.tmp_release_checks\v0.6.9-rc.3\focused-aeb08c048c\result.json`
- `FINAL_REG_tests/test_548d_flag_orientation.py`：rc=0，`5 passed in 0.65s`；`L1 focused passed  1.17s  E:\boardwise\.tmp_wt\wp-flyback-grammar\.tmp_release_checks\v0.6.9-rc.3\focused-57b0657394\result.json`
- `FINAL_REG_tests/test_owner_rules.py`：rc=0，`16 passed in 10.79s`；`L1 focused passed  11.4s  E:\boardwise\.tmp_wt\wp-flyback-grammar\.tmp_release_checks\v0.6.9-rc.3\focused-3ad09fd4ea\result.json`
- `FINAL_REG_test_201b_placement.py`：rc=0，`45 passed in 62.63s (0:01:02)`；`L1 focused passed  63.25s  E:\boardwise\.tmp_wt\wp-flyback-grammar\.tmp_release_checks\v0.6.9-rc.3\focused-48ac8bdd5e\result.json`
- `tests/test_053b_drawcompiler.py` 最终全文件实测：见上方 `FINAL_053b_full`（与基线 `98 passed, 2 skipped` 完全一致）。

最终代码上的变异（`.tmp_wpf` 字节写回恢复 + SHA-256 断言一致）：
- `M-A`：rc=1，failed=['test_t_a_aligned_order_origins_repaired_and_one_ruler']，`['FAILED tests/test_wp_flyback_grammar.py::test_t_a_aligned_order_origins_repaired_and_one_ruler', '1 failed, 1 passed in 2.06s', 'L1 focused failed  2.58s  E:\\boardwise\\.tmp_wt\\wp-flyback-grammar\\.tmp_release_checks\\v0.6.9-rc.3\\focused-eadd314f96\\result.json', '修复后仅复测失败项  python tools/release_check.py retry-failed focused-eadd314f96']`，恢复后 SHA-256 一致=True
- `M-NEG-A`：rc=1，failed=['test_t_a_aligned_order_origins_repaired_and_one_ruler', 'test_t_a_negative_control_wrong_side_still_refused']，`['FAILED tests/test_wp_flyback_grammar.py::test_t_a_aligned_order_origins_repaired_and_one_ruler', 'FAILED tests/test_wp_flyback_grammar.py::test_t_a_negative_control_wrong_side_still_refused', '2 failed in 2.07s', 'L1 focused failed  2.6s  E:\\boardwise\\.tmp_wt\\wp-flyback-grammar\\.tmp_release_checks\\v0.6.9-rc.3\\focused-e5a4033493\\result.json', '修复后仅复测失败项  python tools/release_check.py retry-failed focused-e5a4033493']`，恢复后 SHA-256 一致=True

另：原型 B 阶段已完成 M-B 与 M-NEG-B（分别使 T-B 正测与 T-B 负控变红，`1 failed, 3 passed`，恢复 SHA 一致），因 B 源码回退仅作 B 诊断证据保留，不计入最终交付变异。

## 4. 真实 19 件反激非岛页 `flyback` 正路离线对照（1170×825，grid=5）

- 改前（基线原字节，A=`pure_grammar`、B=保留 `sidePreferences` 去 `islands/modules`、B2=去 `islands/modules/mainPaths` 三输入实测一致）：`ok=False`、`cand=0`、~29.3–29.5s、`truncated=False`，拒因分类均为 `{"layout-unsat": 2, "presentation-poor": 5}`；5 条 `presentation-poor` 首因分别为 `left-of(R8, U4)`、`right-of(C10, U5)`、`near(C13, T1)`、`near(R15, R3)`、`right-of(D3, T1)`；2 条 `layout-unsat` 为 `SEC_GND`（C13.2）与 `PGND`（R10.2）旗引线无座。
- 中间态 A+B（B 初版豁免，未提交）：A、B 输入 40s 预算下 `presentation-poor` 从 5 降到 4（`left-of(R8,U4)` 等构造梯级首因变化，`_topology_placement` 的 `D3/T1` 同列拒因闭合），编译首次越过旗座/关系闸推进到 **routing forward search**，在 `40.03s` 预算处截断（`truncated=True`，`cand=0`）；给 75s 诊断预算时 `47.1s` 结束（`truncated=False`）剩余 `layout-unsat:3`（首因 `SEC_GND` 在 `C13.2`）与 `presentation-poor:4`。这证明 A 修复让编译推进到了更深阶段，但也暴露 A 正路在剩余梯级/布线预算与 `C13.2` 旗座上的独立后续缺口。
- 最终提交（A-only，B 已回退）`time_budget_s=40.0` 实测：

| 输入 | ok | cands | 秒 | truncated | 拒因分类计数 | 首条 failure 摘要 |
| --- | --- | --- | --- | --- | --- | --- |
| A_pure | False | 0 | 40.04 | True | `{"layout-unsat": 2, "presentation-poor": 4}` | `the routing forward search stopped after 29824 heap pop(s): 40.03 s elapsed against time_budget_s=40s for the whole compile — the search was cut short, so this ` |
| B_keepSidePref | False | 0 | 40.01 | True | `{"layout-unsat": 2, "presentation-poor": 4}` | `the routing forward search stopped after 30208 heap pop(s): 40.00 s elapsed against time_budget_s=40s for the whole compile — the search was cut short, so this ` |

各输入剩余拒因样本（前 4 条）：
- `A_pure`:
  - `net 'SEC_GND' is named by a flag of its own on C13.2 at (220, 560) (069 sec.1), and no lead fits anywhere around that pad: every direction the ladder tries — the pad's own escape side first, then up, down and both across — lands the flag's glyph, its name row and their clearance on a part, a text ro`
  - `the relation left-of(R8, U4) is not honoured by the shape of U4's own symbol — the pin the branch hangs off, U4.1 on net FB_SENSE, sits at (265, 515), which is not to the left of U4's origin (210, 510), so the branch this symbol allows lands on the wrong side of it: measured (210, 435) and (210, 510`
  - `net 'PGND' is named by a flag of its own on R10.2 at (305, 255) (069 sec.1), and no lead fits anywhere around that pad: every direction the ladder tries — the pad's own escape side first, then up, down and both across — lands the flag's glyph, its name row and their clearance on a part, a text row, `
  - `the relation right-of(C10, U5) is not honoured by the shape of U5's own symbol — the pin the branch hangs off, U5.4 on net COMP, sits at (195, 360), which is not to the right of U5's origin (240, 350), so the branch this symbol allows lands on the wrong side of it: measured (130, 280) and (240, 350)`
- `B_keepSidePref`:
  - `net 'SEC_GND' is named by a flag of its own on C13.2 at (220, 560) (069 sec.1), and no lead fits anywhere around that pad: every direction the ladder tries — the pad's own escape side first, then up, down and both across — lands the flag's glyph, its name row and their clearance on a part, a text ro`
  - `the relation left-of(R8, U4) is not honoured by the shape of U4's own symbol — the pin the branch hangs off, U4.1 on net FB_SENSE, sits at (265, 515), which is not to the left of U4's origin (210, 510), so the branch this symbol allows lands on the wrong side of it: measured (210, 435) and (210, 510`
  - `net 'PGND' is named by a flag of its own on R10.2 at (305, 255) (069 sec.1), and no lead fits anywhere around that pad: every direction the ladder tries — the pad's own escape side first, then up, down and both across — lands the flag's glyph, its name row and their clearance on a part, a text row, `
  - `the relation right-of(C10, U5) is not honoured by the shape of U5's own symbol — the pin the branch hangs off, U5.4 on net COMP, sits at (195, 360), which is not to the right of U5's origin (240, 350), so the branch this symbol allows lands on the wrong side of it: measured (130, 280) and (240, 350)`

结论与诚实声明：A 阻塞点已在代码层闭合（因果测试先红后绿、M-A/M-NEG-A 变异有效、053b 基线恢复一致、编译越过拓扑关系闸进入布线搜索）；**G1（`ok=True` 且 `cand>=1`）本批未达成**，未造假通过。剩余独立缺口为：① 阻塞点 B（`C13.2` 周围文字行/外脚拥挤及 `R10.2` 与邻件本体 0.5 单位擦边的本体安全引线出座，需不触发 `wire-through-body` 的解法）；② A 正路布线搜索在 40s 预算内未完成（以及 `presentation-poor` 剩余 4 类拒因）。CLI `draw compile` 因 `cand=0` 退出 rc=5，无候选 SVG/PNG 可渲染（本地 `.tmp_wpf` 已记录）。

## 5. 纪律与证据路径

- 所有验收测试均走 `python tools/swarm_task.py run-tests`（L0/L1，`--mode focused` 一次一个文件），未直调 pytest 做验收，未跑 L2/L3，未触碰 `test_620a`/`test_618`/`PROVENANCE.md`/`result.json`/`tests/fixtures/`。
- 纯离线，未启停 bridge daemon，未连真机；变异恢复只用 `.tmp_wpf` 字节写回 + SHA-256 断言。
- 探针与原始日志均在本地 gitignored 目录 `.tmp_wpf/`（如 `probe3.json`、`probe4.json`、`cap_flag.json`、`all_run_logs.json`、`final_check.json`、`final_real/summary.json`、`finish_all_stdout.txt`），不作为跨 worktree 跟踪链接。
