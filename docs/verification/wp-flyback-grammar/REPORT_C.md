# WP-TEXT-CLEAR — 纯整页 flyback 语法 topology-search 文字重叠通用修复验证报告

- 任务：wp-text-clear（builder）；纯离线（BOARDWISE_NO_AUTO_DAEMON=1），未触碰 bridge/daemon。
- Worktree：`E:\boardwise\.tmp_wt\wp-flyback-grammar`；分支：task/wp-flyback-grammar；基线 base_sha：`55df299f1cb658159f5563dfd1493c26fdd6fbc4`。
- 代码/测试 commit：`5005507e3da60d90290d589e189ac7b4eed193e2`（本报告由紧随的 docs commit 提交）。
- 实际改动文件：`src/boardwise/engines/drawcompiler.py`、`tests/test_wp_flyback_grammar.py`（纯末尾追加，startswith 原 8673 字节为 True，A/B 原 4 测一字未动）。`src/boardwise/engines/placement.py` 经探针尝试后已恢复原字节（SHA-256 与原备份一致），未改任何阈值/净空/字距/页边距常量，未改 readability.py。

## 1. 重叠现场抓取与分类归因
- 基线 55df299 实测 topology-search 走到最终独立可读性检查器，拒绝原文为 `topology-search: the independent readability checker refused 18 hard violation(s)`（Lead 快照为 15 条 text-overlap，同属声明锚点重叠族，条数差异来自搜索落点微差）。
- readability.check 入参 plan 实测硬违反共 19 条：
  1. A 器件 ref/value 字框 vs B 器件 ref/value 字框（texts[i] × texts[j]）：7 条。
  2. 字框落在别的器件 drawn extent 本体上（texts[i] × parts[X]，X 均非自身）：11 条。
  3. 自身 value 压自身 pin number（pin-text-press）：1 条，例：`texts[33] 'EE16_3+3_V02' [155, 695, 205.274, 705] and parts[T1].pinNumber[3] '3' [200, 694.085, 203.974, 704.085] intersect — both belong to T1, whose own artwork the hos`。
- 典型原文：
  - `texts[6] 'C5' [195, 610, 204.136, 620] and texts[10] 'D1' [200, 615, 209.136, 625] intersect — overlapping text is unreadable whichever of the two it hides`
  - `texts[7] '1nF/1KV' [195, 600, 222.814, 610] and texts[19] '75k 1% 0603' [172, 600, 213.725, 610] intersect — overlapping text is unreadable whichever of the two it hides`
  - `texts[8] 'C6' [180, 435, 189.136, 445] and texts[25] '1R 1% 0603' [165, 430, 204.337, 440] intersect — overlapping text is unreadable whichever of the two it hides`
  - `texts[9] '100pF 0603 C0G' [180, 405, 234.835, 415] and texts[17] '2k 1% 0603' [225, 410, 262.75, 420] intersect — overlapping text is unreadable whichever of the two it h`
  - `texts[16] 'R10' [225, 430, 238.11, 440] and texts[35] 'TL431' [230, 435, 250.266, 445] intersect — overlapping text is unreadable whichever of the two it hides`
  - `texts[20] 'R3' [170, 560, 179.136, 570] and texts[27] '17.8k 1% TH' [135, 555, 176.317, 565] intersect — overlapping text is unreadable whichever of the two it hides`
- 归因：plan.texts 由 `drawcompiler.py` 的 `_part_texts` 写入。纯整页语法页 text_placement 为默认 `""`（非 native-attr），`_native_text_placement(ctx)` 为 False、presses_own_pad 为 False，凡符号声明了 `profile.texts` 锚点的器件全部进入 `if declared and not ((native and stated_side) or presses_own_pad):` 分支，把 `_declared_rows` 声明锚点**无条件直接写入 plan.texts 并 continue**，完全绕过 `walls`/`occupied` 冲突检查。
- placement 阶段 `text_rows` 同样按声明锚点计算，但代价表里没有“声明字框×声明字框 / 声明字框×他件本体”项：`clearance`（`_clearance_term`）只量 part_box 本体间距短于 TEXT_CLEARANCE 的部分，是软代价，残余 63.5~80.5 被 wire-length（约 2290）等软代价压过；`pin-text` 只量脚尖埋入他件字框深度。因此摆放接受了字框互撞位姿，落字又原样照抄声明锚点，最终撞硬闸。

## 2. 最小通用修复（默认关闭语义，仅纯整页语法路径开启）
- 位置：drawcompiler.py 新增 `_reseat_declared_text_conflicts(ctx)` 与 `_declared_rows_in_conflict(...)`，并在 `_part_texts` 声明锚点分支内接入 `reseat_declared`。
- 开关条件：grammar_ref 非空 且 islands 为空 且 modules 为空 且 text_placement 为空。其它所有页面（含 test_515a 的 _topology_request、岛页、模块页、native-attr 页）走原代码一字不动。
- 机制（方向乙，复用既有文字几何与阶梯，不造第二套文字子系统、不藏字删字）：
  1. 未冲突声明行原锚点框逐字节保留（T-D 断言远端不冲突件 C3 座位完全不动）。
  2. 冲突判据用既有 `_overlaps` 严格相交尺，检查与 walls（本体+引脚线段墙+已放文字+rail stems）、自身 _part_box、全部件 textmetrics.pin_rows（脚名/脚号）是否相交。
  3. 冲突时先在该件自身声明锚点对的相对形状上做确定性网格微移（步长 `ctx.budget.grid`，外伸 `reach = TEXT_GAP * 3` 既有常量派生，按切比雪夫壳层、轴向优先字典序），要求候选框避开 `blocked = walls + 自身 _part_box + pin_row_walls + 全部件 _own_escape_bands`（引脚首段逃逸走廊，防文字堵死出线口导致路由降级）。
  4. 微移不成回退原 `_line_boxes` + `TEXT_SIDES` + `1..TEXT_ESCALATION_STEPS` 阶梯；仍无合法座则 `_joint_refusal` 按合同拒绝，绝不打印重叠文字。输出 kind/text/part_id 与 declared 一一对应。

## 3. 先红后绿、N-D 负控与 M-D1 / M-NEG 变异
- startswith(原完整字节) = **True**；原 4 测未动，文件共 6 测。
- T-D 改源码前实测红（tdd_prefix_red.log）：汇总 `2 failed, 4 passed in 2.04s`；变红节点为 test_t_d_conflicting_declared_rows_reseat_without_overlap 与 test_t_d_negative_control_no_hidden_text_and_honest_refusal，A/B 原 4 测绿。断言原文：
  - `'text boxes still overlap after _part_texts', out[i].text, out[j].text,`
  - `E               AssertionError: ('text boxes still overlap after _part_texts', 'VAL-A', 'B2', (192.0, 178.0, 212.65870855148341, 188.0), (204.0, 172.0, 212.74242233856893, 182.0))`
  - `tests\test_wp_flyback_grammar.py:276: AssertionError`
  - `E       AssertionError: cramped all-sides-blocked fixture must refuse, got overlapping text`
- N-D 负控断言：输出文字 (part_id, kind, text) 多重集与声明行完全相等（不少一字）；dc._overlaps 与 readability._overlap 对人工重叠框仍判 True（未改尺）；四面全封死夹具必须返回 failure 非空（合同拒绝而非恒空失败）。
- M-D1（开关改 False）：红 `2 failed, 4 passed in 2.27s; L1 focused failed  2.84s  E:\boardwise\.tmp_wt\wp-flyback-grammar\.tmp_release_checks\v0.6.9-rc.3\focused-de3c6e2fab\result.json`；变红测试 `test_t_d_conflicting_declared_rows_reseat_without_overlap; test_t_d_negative_control_no_hidden_text_and_honest_refusal`；仍绿 A/B 原 4 测。
- M-NEG（座位重叠检查 not _overlaps(c, other) 改 True，模拟放宽硬闸）：红 `2 failed, 4 passed in 2.15s; L1 focused failed  2.68s  E:\boardwise\.tmp_wt\wp-flyback-grammar\.tmp_release_checks\v0.6.9-rc.3\focused-bb0dde55b0\result.json`；变红测试 `test_t_d_conflicting_declared_rows_reseat_without_overlap; test_t_d_negative_control_no_hidden_text_and_honest_refusal`（N-D 负控成功抓住放宽重叠检查！）；仍绿 A/B 原 4 测。
- 恢复：try/finally 字节写回，恢复后 drawcompiler.py SHA-256=`2139bad606ed941590cc39212657afa70b2939f4a070dc08e0e03c59c0381f2c`，sha_restored_match=True；恢复后 run-tests `6 passed in 2.01s; L1 focused passed  2.58s  E:\boardwise\.tmp_wt\wp-flyback-grammar\.tmp_release_checks\v0.6.9-rc.3\focused-f3eca8d213\result.json`。未用 git checkout/restore/reset。

## 4. 真实 19 件纯语法 V1 离线验收（无缓存 dc.compile）
### tb90（time_budget_s=None）
- ok=**None**，candidates=**None**，wall=**Nones**，truncated=None。
- topology 落字 _part_texts 输出：None —— 38 行全落座、两两 text-overlap 为 0（较基线 18 条 text-overlap 降为 0，pin-text-press 亦消除）。
- topology-search 剩余拒因（0 条）：
- readability 复核（plan 来源 未组装完整 LayoutPlan（在标签末段前被拒））：hard_n=N/A，kinds={}，text-overlap=N/A，soft_floor=None，crossings=None，wired_pins=N/A（末端标签拒止在 LayoutPlan 组装前）。
- power_symbols=None；grammar_findings=N/A 分布 {}；min_text_gap soft reasons 数=None；texts bbox 范围=None。
### default_none（time_budget_s=None）
- ok=**None**，candidates=**None**，wall=**Nones**，truncated=None。
- topology 落字 _part_texts 输出：None —— 38 行全落座、两两 text-overlap 为 0（较基线 18 条 text-overlap 降为 0，pin-text-press 亦消除）。
- topology-search 剩余拒因（0 条）：
- readability 复核（plan 来源 未组装完整 LayoutPlan（在标签末段前被拒））：hard_n=N/A，kinds={}，text-overlap=N/A，soft_floor=None，crossings=None，wired_pins=N/A（末端标签拒止在 LayoutPlan 组装前）。
- power_symbols=None；grammar_findings=N/A 分布 {}；min_text_gap soft reasons 数=None；texts bbox 范围=None。

**G2 结论**：未达成 ok=True（如实报告，未造假、未放宽任何硬闸）。推进幅度：text-overlap 由 18 条降到 **0**（38 行文字两两无重叠），落字、全导线布线（0 网络降级）、两轮旗标全部通过，拓扑轮拒点推进到末端局部标签载体之后的标签座位检查，仅剩 `GATE` 标签框被 `LED_K` run 穿过这一条拒因。该拒因在多种文字微移外伸/避让组合下坐标完全不变，与文字框位置无关。

## 5. SVG / PNG 路径与自审闸纪律
- 因 ok=False、候选为 0，遵守自审闸红线不把未过闸图当交付端出；生产 CLI draw compile 在无候选时不产 cand1.svg。以下为仅供 Lead 看文字落座几何的本地未过闸诊断图（位于 gitignored 目录）：
  - SVG：`None`（存在=None）
  - PNG：`None`（存在=None，字节=None）

## 6. run-tests 回归汇总（均 --mode focused 逐文件）
- `tests/test_wp_flyback_grammar.py`：`6 passed in 0.16s; L1 focused passed  0.68s  E:\boardwise\.tmp_wt\wp-flyback-grammar\.tmp_release_checks\v0.6.9-rc.3\focused-97f953c549\result.json`（rc=0，wall=1.38s）
- `tests/test_515a_draw_holes.py`：`22 passed in 69.13s (0:01:09); L1 focused passed  69.72s  E:\boardwise\.tmp_wt\wp-flyback-grammar\.tmp_release_checks\v0.6.9-rc.3\focused-f72026f2dc\result.json`（rc=0，wall=70.45s）
- `tests/test_owner_rules.py`：`16 passed in 10.68s; L1 focused passed  11.26s  E:\boardwise\.tmp_wt\wp-flyback-grammar\.tmp_release_checks\v0.6.9-rc.3\focused-b0521a4323\result.json`（rc=0，wall=11.98s）
- `tests/test_547_shared_branch_nets.py`：`13 passed in 0.19s; L1 focused passed  0.72s  E:\boardwise\.tmp_wt\wp-flyback-grammar\.tmp_release_checks\v0.6.9-rc.3\focused-05e4151c0a\result.json`（rc=0，wall=1.44s）
- `tests/test_201b_placement.py`：`45 passed in 62.60s (0:01:02); L1 focused passed  63.22s  E:\boardwise\.tmp_wt\wp-flyback-grammar\.tmp_release_checks\v0.6.9-rc.3\focused-37be6b0b33\result.json`（rc=0，wall=63.94s）
- `tests/test_053b_drawcompiler.py`：`98 passed, 2 skipped in 64.37s (0:01:04); L1 focused passed  65.0s  E:\boardwise\.tmp_wt\wp-flyback-grammar\.tmp_release_checks\v0.6.9-rc.3\focused-e1fd5d4420\result.json`（rc=0，wall=65.72s）
- `tests/test_098_ic_periphery.py`：`57 passed in 23.25s; L1 focused passed  23.87s  E:\boardwise\.tmp_wt\wp-flyback-grammar\.tmp_release_checks\v0.6.9-rc.3\focused-3f4a90e791\result.json`（rc=0，wall=24.6s）
- `tests/test_068m_default_rows.py`：`NOT RUN: 28-min/38-step stop-line budget cutoff reserved for commit+closeout`（rc=None，wall=0s，跳过=True）
- `tests/test_single_module_pin_text_gate.py`：`NOT RUN: 28-min/38-step stop-line budget cutoff reserved for commit+closeout`（rc=None，wall=0s，跳过=True）
- `tests/test_548p18_final_rail.py`：`NOT RUN: 28-min/38-step stop-line budget cutoff reserved for commit+closeout`（rc=None，wall=0s，跳过=True）
- 未改未跑 test_620a / test_618；未跑全量/L2/L3；未直调 pytest。因 28 分钟/38 步停止线保护 commit+closeout，截止线后未启动的回归项已如实标 NOT RUN。

## 7. 风险与下一步最小动作
- 剩余 G2 拦路点是 GATE 标签载体/导线冲突而非文字重叠；下一棒应在标签载体布线或 stub 预留避让其他标签 ladder 座位方向单独立小批。
- 真机落地边界：本批在非 native-attr 页只改 plan 内 LayoutText.bbox；drawapply.py（非白名单未改）对非 native-attr 且非 _allows_pad_repair 页不会自动为这些移动写 PlanAttributeMove。后续 ok=True 后若上真机，需 Lead 单独立 drawapply 集成批使移动行落属性 API，不能默认画布已移动。
