# WP-FB-SEAT-B：摆放层旗位预留全 rung 保护修复（纯离线）

- worktree / 分支：`E:/boardwise/.tmp_wt/wp-flyback-grammar` / `task/wp-flyback-grammar`；`base_sha` = `c810afe5a9640de951567f98ddd7470ab7fd2b32`（含 A 的 `_repair_relation_origins`）。
- 全程纯离线（`BOARDWISE_NO_AUTO_DAEMON=1`），未触碰 bridge/真机，未改任何阈值/净空/字距/页边距/权重常量，未改网表，未改除 `tests/test_wp_flyback_grammar.py` 以外任何测试文件。
- 最终文件 SHA-256：`placement.py` = `94e55f7f5d5f5a8dc3f4380190252a50431ff122e2fec855352f9da2c63980cd`；`drawcompiler.py` = `60bc7dd61c9dab4053a9270ca01cf5fa97144e212dc609e15e82451320a42c7f`。

## 1. 根因实证与对「终态门」前提的关键纠正

### 1.1 `_flag_seats` 全 rung vs `_priced_seats` 丢 rung（实测）
| 电源/地网 | `_flag_seats` 全部 rung | `_priced_seats` 保留 | 被丢弃的备选脚 |
| --- | --- | --- | --- |
| `SEC_GND` | `C11.2, C13.2, R8.2, T1.6, U4.3` | `C11.2` | **`C13.2`**, `R8.2`, `T1.6`, `U4.3` |
| `PGND` | `C10.2, C6.2, R10.2, R5.2, U5.3` | `C10.2` | **`R10.2`**, `C6.2`, `R5.2`, `U5.3` |
| `HVDC` | `T1.1, C5.2, R15.2` | `T1.1` | `C5.2`, `R15.2` |
| `SEC_12V` | `D3.1, C11.1, C13.1, R7.1, R9.1` | `D3.1` | `C11.1`, `C13.1`, `R7.1`, `R9.1` |

`_priced_seats`（`placement.py:2559`）按 `net_id` 只留第一个 rung；上游 `_flag_seats`（`drawcompiler.py:5660`）因摆放前无几何把点全给 `(0,0)`，首 rung 退化为排序首成员 `C11.2`，`C13.2` 被丢弃。`.tmp_wpf/cap_flag.json` 复核确认 `C13.2`（`SEC_GND`，在 `(220,560)`）周围全是外网脚点（`C5.1` CLAMP、`R3.2` CLAMP_B、`Q1.2` SW、`R15.1` CLAMP_B）与 `Q1` 文字行，所有 `ruler=True` 候选均撞 `solid`。

### 1.2 关键纠正：`res.failures` 那条 `C13.2` 不是拓扑搜索候选的拒因
- `_no_candidate_failures`（`drawcompiler.py:33023–33060`）返回 `failures[0]`，即第一个被拒变体 `spacing=1 pose-variant=0` 的拒因（docstring：`Why no candidate survived — the first variant's own measured reason`）。
- 该变体摆放来自构造梯 `_place_chain_and_shelf`（`_place` 在 `drawcompiler.py:7452`，`pose_index >= 0` 永不调用 `placement.place`/`_flag_room_term`）。所以改 `placement.py` 旗位预留计价结构上不改变 `res.failures`。
- 真正跑 `placement.place` 的是最后才轮到的 `topology-search`（`drawcompiler.py:21269` `_topology_round`、`:7447` `_topology_placement`）。基线 `c810afe` 下 `topology-search` 已过关系闸与全部旗座闸，实际拒因在更后段（`rejected` 第 7 条）：
  `the label 'CLAMP' at (290, 580) has a conductor through its box that no seat on its own ladder clears: a PGND run runs through [269.25, 563, 310.75, 572] ... 1 net(s) were already downgraded from a wire to a name at each pin (FB_SENSE) because the router could not join them ...`（`layout-unsat`）。
- 基线 `topology-search` 上 `_flag_room_term` 只算首 rung 本体（`102.68`，4 个首 rung）；`C13.2` 备选 rung 预留框 `(204.5,505.5,235.5,560.0)` 压着 `C11` 本体 724.5 units²、`R8` 字框、`C11.1` 外网脚点，全部被丢弃且原计价不看字框/脚点。

## 2. 旧测试钉检查结论
- 无测试直接调 `_priced_seats`；但 `tests/test_515a_draw_holes.py:751` `test_the_full_seat_set_costs_exactly_what_its_first_rung_costs` 钉死 `_topology_request(ctx)` 经 `pl.evaluate` 的各项代价值与 detail 必须等于只留首 rung 的输入且 detail 含首 rung 个数计数。`tests/test_201b_placement.py:720` 以 3 个位置参数直调 `_flag_room_term`。任务书禁止改旧测试文件。
- 设计：不改 `_priced_seats` 与 `_flag_room_term` 默认分支；新增默认 `False` 的 `PlacementInput.protect_all_flag_rungs`；仅在 `_topology_placement` 调 `placement.place` 前对纯整页语法页（`grammar_ref` 非空、无 `islands`、无 `modules`）开启。`test_515a` 直调 `_topology_request` 不受影响，带 `modules` 的模块页保持原路径。

## 3. 修改位置与原理（零碰撞判据放宽）
- `placement.py`：第 1365 行字段 `protect_all_flag_rungs`；第 2471 行 `evaluate` 传 `state`；第 2586 行 `_flag_room_term` 分流（第 4 参默认 `None`，兼容旧 3 参调用）；第 2662、2702 行新增 `_rects_union_area` 与 `_flag_ladder_room_term`。
- `drawcompiler.py`：第 5823 行 `_topology_placement` 在 `placement.place(request)` 前用 `replace` 开启开关。未触碰 `_repair_relation_origins` 或阈值常量。
- `_flag_ladder_room_term`：同一 `net_id` 的全部 rung 预留框取并集（不重复叠加），计外来本体框重叠面积 + 外来 `text_rows` 字框重叠面积（排除本 rung 所属件自身本体/字框，与 `_pin_text_term` 一致；`text_rows` 平移不变性在真实 flyback 全 part/pose 断言为 True）+ 外网引脚点埋深（复用 `_burial_depth`，同网脚点与同件脚点不罚）。软代价，引线/字框/净空判据未动。

## 4. 新测试、先红后绿与 startswith
- `tests/test_wp_flyback_grammar.py` `startswith(原 A-only 3687 字节)` = **True**。纯合成 `P1/P2/P3/PX`、`RAIL_N/OTHER_N`，import 在函数内，不读外部文件。
- T-C：同网 3 rung，压第 2、第 3 rung 时保护代价 > 0（旧首 rung 计价为 0.0），全空走廊严格 0.0。
- N-C：0 < shallow < deep 单调性；外来字框侵入非首 rung 且本体框在走廊外时代价 > 0；`flag_seats=()` 时两开关均为 0；开关关闭保持首 rung 行为。
- 改源码前实测红（`2 failed, 2 passed in 0.21s`）原文：
  - T-C：`AssertionError: ('rung 2 body intrusion unpriced', 0.0)`（`assert 0.0 > 0.0`）；
  - N-C：`AssertionError: ('protection non-vacuous / monotone', 0.0, 0.0)`（`assert 0.0 < 0.0`）。

## 5. 真实 19 件非岛页 `flyback` 离线验收（90s 预算）
**G1 未达成（`ok=False, cand=0`），如实交付。**
| 指标 | 输入 A 改前 | 输入 A 改后 | 输入 B 改前 | 输入 B 改后 |
| --- | --- | --- | --- | --- |
| `ok` / `cand` | False / 0 | False / 0 | False / 0 | False / 0 |
| 墙钟秒 / `truncated` | 44.99 / False | 47.05 / False | 46.27 / False | 47.05 / False |
| `res.failures` 条数 / 类别 | 1 / `layout-unsat` | 1 / `layout-unsat` | 1 / `layout-unsat` | 1 / `layout-unsat` |
| `res.rejected` 条数 / 类别分布 | 7 / `layout-unsat`:3, `presentation-poor`:4 | 7 / `{"layout-unsat": 3, "presentation-poor": 4}` | 7 / `layout-unsat`:3, `presentation-poor`:4 | 7 / `{"layout-unsat": 3, "presentation-poor": 4}` |
| `topology-search` 拒因阶段 | 标签落座闸（`CLAMP` 被 `PGND` 走线穿框，`FB_SENSE` 降级，未进可读性检查） | **过全部旗座/关系/布线/标签闸，推进至最终可读性检查器**，仅 15 条 `text-overlap` 硬违反 | 同 A | 同 A |

- 改后 `res.failures` detail 原文（与改前一致，因 `failures[0]` 来自构造梯）：
  `net 'SEC_GND' is named by a flag of its own on C13.2 at (220, 560) (069 sec.1), and no lead fits anywhere around that pad: every direction the ladder tries — the pad's own escape side first, then up, down and both across — lands the flag's glyph, its name row and their clearance on a part, a text row, another net's wire or the page's edge. The flag is not drawn on the pin instead: standing there its glyph opens across the run that leaves the pin and its name row prints over whatever is beside it, which is the shape 岳 read as a short on the landed page — and the name had nowhere to go either: 3 net(s) were already downgraded from a wire to a name at each pin (HVDC, SEC_12V, SEC_GND) because the router could not join them, and this drawing was still refused on top of that, so neither the long wire nor the name has a way out on this page — 7 variant(s) were built and refused inside the budget (a finite search says 'not found inside the budget', never 'no solution')`
- 改后 `topology-search` 拒因 detail 原文（A、B 相同）：
  `topology-search: the independent readability checker refused 15 hard violation(s) — [text-overlap] texts[3] + texts[22]: texts[3] '220uF/25V-SMT' [230, 495, 282.44, 505] and texts[22] 'R4' [255, 490, 264.136, 500] intersect — overlapping text is unreadable whichever of the two it hides`
- 因 `cand=0`，`rd.check` 各项指标、`wired_pins`、T1.2/T1.5、`grammar_findings`、`power_symbols` 旗列表、`min_text_gap` 无候选可测（N/A）。构造梯其余 `presentation-poor` 变体（`left-of(R8,U4)`、`right-of(C10,U5)`、`near(C13,T1)`、`near(R15,R3)`）不变。
- 生产 CLI `draw compile`（`.tmp_wpf_b/v1_after_spec.json` 已写）：实测 rc = **5**，`cand1.svg` 存在 = **False**（无候选故无 SVG，不造假；详见 `.tmp_wpf_b/cli_result.json`）。

## 6. 变异验证（字节备份 + try/finally 恢复 + SHA-256 一致）
- 恢复后 `placement.py` SHA-256 与改后原字节一致（`94e55f7f5d5f5a8dc3f4380190252a50431ff122e2fec855352f9da2c63980cd`），恢复后复跑 `4 passed in 0.31s`。
| 变异 | 内容 | 汇总行 | 变红测试 | 仍绿测试 |
| --- | --- | --- | --- | --- |
| M-B1 | 恢复每网只算一个 rung | `2 failed, 2 passed in 0.44s` | `test_t_c_all_flag_rungs_are_protected_not_only_head,test_t_c_negative_control_flag_protection_monotonic_and_non_vacuous` | `test_t_a_aligned_order_origins_repaired_and_one_ruler,test_t_a_negative_control_wrong_side_still_refused` |
| M-B2 | 回退字框走廊对象范围 | `1 failed, 3 passed in 0.35s` | `test_t_c_negative_control_flag_protection_monotonic_and_non_vacuous` | `test_t_a_aligned_order_origins_repaired_and_one_ruler,test_t_a_negative_control_wrong_side_still_refused,test_t_c_all_flag_rungs_are_protected_not_only_head` |
| M-NEG | 保护代价强制恒 0 | `2 failed, 2 passed in 0.37s` | `test_t_c_all_flag_rungs_are_protected_not_only_head,test_t_c_negative_control_flag_protection_monotonic_and_non_vacuous` | `test_t_a_aligned_order_origins_repaired_and_one_ruler,test_t_a_negative_control_wrong_side_still_refused` |

M-B1 使 T-C 红；M-B2 只使 N-C 红而 T-C 仍绿；M-NEG 使 N-C 与 T-C 同红。负控全部有效。

## 7. `run-tests` 原始汇总行
| 文件 | 汇总行 | 备注 |
| --- | --- | --- |
| `tests/test_wp_flyback_grammar.py` | `4 passed in 0.16s` / `L1 focused passed  0.68s  E:\boardwise\.tmp_wt\wp-flyback-grammar\.tmp_release_checks\v0.6.9-rc.3\focused-5ecea3c3f0\result.json` | 最终提交字节复跑 |
| `tests/test_053b_drawcompiler.py` | `98 passed, 2 skipped in 65.77s (0:01:05)` / `L1 focused passed  66.42s  E:\boardwise\.tmp_wt\wp-flyback-grammar\.tmp_release_checks\v0.6.9-rc.3\focused-7b2e79b995\result.json` | 最终提交字节复跑 |
| `tests/test_owner_rules.py` | `16 passed in 11.01s` / `L1 focused passed  11.72s  E:\boardwise\.tmp_wt\wp-flyback-grammar\.tmp_release_checks\v0.6.9-rc.3\focused-c50aae8f69\result.json` | 最终提交字节复跑 |
| `tests/test_201b_placement.py` | `45 passed in 62.01s (0:01:02)` / `L1 focused passed  62.62s  E:\boardwise\.tmp_wt\wp-flyback-grammar\.tmp_release_checks\v0.6.9-rc.3\focused-8a9a403397\result.json` | 最终字节 `--mode focused` |
| `tests/test_547_shared_branch_nets.py` | `13 passed in 0.18s` / `L1 focused passed  0.68s  E:\boardwise\.tmp_wt\wp-flyback-grammar\.tmp_release_checks\v0.6.9-rc.3\focused-6dfc922c22\result.json` | 通过（后两者为 `flag_seats`/`FlagReservation` 额外选跑文件） |
| `tests/test_098_ic_periphery.py` | `57 passed in 23.77s` / `L1 focused passed  24.39s  E:\boardwise\.tmp_wt\wp-flyback-grammar\.tmp_release_checks\v0.6.9-rc.3\focused-d5a7ef108b\result.json` | 通过（后两者为 `flag_seats`/`FlagReservation` 额外选跑文件） |
| `tests/test_515a_draw_holes.py` | `22 passed in 77.94s (0:01:17)` / `L1 focused passed  78.53s  E:\boardwise\.tmp_wt\wp-flyback-grammar\.tmp_release_checks\v0.6.9-rc.3\focused-3a56f039b1\result.json` | 通过（后两者为 `flag_seats`/`FlagReservation` 额外选跑文件） |
| `tests/test_548d_flag_corridor.py` | `23 passed in 0.23s` / `L1 focused passed  0.74s  E:\boardwise\.tmp_wt\wp-flyback-grammar\.tmp_release_checks\v0.6.9-rc.3\focused-38d90dc545\result.json` | 通过（后两者为 `flag_seats`/`FlagReservation` 额外选跑文件） |

- `test_053b` 最终实测 `98 passed, 2 skipped in 65.77s (0:01:05)`，保持 `98 passed, 2 skipped` 基线。
- `test_201b` 过程披露：未限定 `modules` 时曾 `1 failed, 44 passed`；原字节 `try/finally` 恢复 `c810afe` 对照单 nodeid 实测 `1 passed in 34.41s`（证明非基线既有红）；按无 `modules` 纯整页收窄开关后恢复 `45 passed`，未改旧测试。
- 未直调 pytest、未跑 L2/L3、未碰 `test_620a`/`test_618`/`PROVENANCE.md`/`fixtures`。

## 8. 剩余缺口与下一步
1. 构造梯 `_place_chain_and_shelf` 仍把 `spacing=1 pose-variant=0` 的 `C13.2` 放进死胡同，且 `_no_candidate_failures` 只报 `failures[0]`；后续判断拓扑候选应看 `res.rejected` 的 `topology-search`。
2. `topology-search` 现已越过关系、全部旗座、布线与标签闸，卡在最终可读性闸的 **15 条 `text-overlap`**（如 `220uF/25V-SMT` 与 `R4`）——属于文字落座/字框拥挤的独立第 3 缺口，需下一批在不放宽字距/净空判据前提下解决。
3. 本地证据：`.tmp_wpf_b/baseline_probe.json`、`.tmp_wpf_b/regression_logs.json`、`.tmp_wpf_b/final_ab_runs.json`、`.tmp_wpf_b/test201b_final.json`、`.tmp_wpf_b/cli_result.json`。

补充：提交后核对发现 `placement.py` 曾被行尾归一误写为全 CRLF（17844 行噪音 diff），已恢复为基线 LF 行尾（逻辑零改动）并复跑 `tests/test_wp_flyback_grammar.py` 得 `4 passed in 0.39s`，上方 `placement.py` SHA-256 已同步更新为 LF 字节哈希。
