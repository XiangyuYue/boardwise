# LW7-TEST-FIX — 旧测试冲突 A/B 分流清理报告

## 0. 基线、环境与纪律

- Worktree `E:/boardwise/.tmp_wt/lw7_test_fix`，分支 `task/lw7-test-fix`，base_sha `9f917475253ccbce8952d61e00ef183b8996e02e`（含全部 LW1–LW7 合并）。
- 只改白名单 26 个测试文件中的 **11 个**；未改 src/**，未改白名单外文件，未新建测试文件，**未整删任何测试函数**。所有原测试函数名保留不变（仅 test_a_read_of_some_other_document... 的 parametrize 参数从旧 answer 字典改为 attr_failure 两个值，仍为 2 个参数实例）。
- 测试全部经 `E:/boardwise/.venv/Scripts/python.exe tools/swarm_task.py run-tests --repo E:/boardwise/.tmp_wt/lw7_test_fix --mode quick ...` 运行（机器内部走 release_check.py quick、-n 0、独立 basetemp），未跑 focused/release/full，未碰真机。
- 环境说明（均非生产代码改动）：
  1. 子进程须显式带 USERPROFILE/HOME/APPDATA/LOCALAPPDATA，否则部分走 Path.home() 的用例报 RuntimeError: Could not determine home directory（中途 run_mid 曾因此误红 16 个，补齐后消失）。本报告 run1 与最终 run2 均带齐。
  2. test_700q_main_path_anchor.py（13 条）与 test_700q_direction_profiles.py（4 条）在 run1 的 17 个失败全是 FileNotFoundError（worktree 内 gitignored evidence/700n、evidence/700q 本地夹具不存在）。从主仓只读复制对应 5 个 JSON 到 worktree 同名 gitignored 路径后，这 2 个文件 0 改动单独复跑 rc=0 全绿（run_700q_with_ev.log），最终 run2 亦全绿。故不计 A 修改也不计 B 回归，证据文件不进 git。

## 1. 总量账本

- run1 汇总行原文：`62 failed, 414 passed, 5 skipped in 194.91s (0:03:14)`（rc=1）
- run1 62 个失败 nodeid = **17 个环境缺本地证据失败**（未改测试）+ **38 个 A 类过时断言失败** + **7 个 B 类未改交回失败**。
- 最终 run2 剩余失败 nodeid 集合与 7 个 B 类 nodeid 完全一致（unexpected=0）。
- 5 个 068p B 测试函数 + 2 个 054 B 测试函数与开工备份逐字节一致：`True`（未 skip/xfail）。

| 文件 | 加行 | 删行 | run1 失败（A/B） | run2 红数 |
| --- | ---: | ---: | --- | ---: |
| `tests/test_037_moveblock.py` | 21 | 6 | 1（A=1/B=0） | 0 |
| `tests/test_054_draw_cli.py` | 177 | 178 | 13（A=11/B=2） | 2 |
| `tests/test_068p_flyback_retry.py` | 6 | 2 | 6（A=1/B=5） | 5 |
| `tests/test_145a_walls.py` | 5 | 4 | 2（A=2/B=0） | 0 |
| `tests/test_530f_gate_tolerance.py` | 32 | 66 | 5（A=5/B=0） | 0 |
| `tests/test_532_part_visibility.py` | 4 | 6 | 2（A=2/B=0） | 0 |
| `tests/test_534_soft_floor.py` | 5 | 16 | 2（A=2/B=0） | 0 |
| `tests/test_664_unflagged_value_rows.py` | 5 | 6 | 4（A=4/B=0） | 0 |
| `tests/test_aa7_text_model_and_wire_segments.py` | 17 | 54 | 3（A=3/B=0） | 0 |
| `tests/test_agentadjusted_layout.py` | 7 | 5 | 3（A=3/B=0） | 0 |
| `tests/test_single_module_pin_text_gate.py` | 18 | 28 | 4（A=4/B=0） | 0 |

## 2. A 类逐项清单（38 个原 run1 A nodeid）

| 文件 | 原 run1 nodeid | 修改意图 |
| --- | --- | --- |
| `tests/test_037_moveblock.py`（+21/-6） | `tests/test_037_moveblock.py::test_a_netflag_anywhere_on_the_wire_refuses_the_redraw` | 裸 plan_wires 遇线上 netflag 不再 MoveRefused，改断言新正交折线经过旗锚点 (630,605) 且折线非空正交。 |
| `tests/test_054_draw_cli.py`（+177/-178） | `tests/test_054_draw_cli.py::test_a_flag_that_is_not_false_is_not_already` | 升级 _FakeEditor 模拟 sch.list_attributes/sch.move_attribute，对齐 053U 属性通道 fail-closed/跳过已 false 语义并断言 0 次 sys.set_document_source（保留安全本意）。 |
| `tests/test_054_draw_cli.py`（+177/-178） | `tests/test_054_draw_cli.py::test_a_hidden_row_that_stays_printed_stops_the_run_before_any_wire` | 升级 _FakeEditor 模拟 sch.list_attributes/sch.move_attribute，对齐 053U 属性通道 fail-closed/跳过已 false 语义并断言 0 次 sys.set_document_source（保留安全本意）。 |
| `tests/test_054_draw_cli.py`（+177/-178） | `tests/test_054_draw_cli.py::test_a_page_the_editor_will_not_focus_stops_the_run` | 升级 _FakeEditor 模拟 sch.list_attributes/sch.move_attribute，对齐 053U 属性通道 fail-closed/跳过已 false 语义并断言 0 次 sys.set_document_source（保留安全本意）。 |
| `tests/test_054_draw_cli.py`（+177/-178） | `tests/test_054_draw_cli.py::test_a_read_of_some_other_document_is_not_this_pages_source[the-answer-is-not-a-page]` | 升级 _FakeEditor 模拟 sch.list_attributes/sch.move_attribute，对齐 053U 属性通道 fail-closed/跳过已 false 语义并断言 0 次 sys.set_document_source（保留安全本意）。 |
| `tests/test_054_draw_cli.py`（+177/-178） | `tests/test_054_draw_cli.py::test_a_read_of_some_other_document_is_not_this_pages_source[the-answer-names-another-document]` | 升级 _FakeEditor 模拟 sch.list_attributes/sch.move_attribute，对齐 053U 属性通道 fail-closed/跳过已 false 语义并断言 0 次 sys.set_document_source（保留安全本意）。 |
| `tests/test_054_draw_cli.py`（+177/-178） | `tests/test_054_draw_cli.py::test_a_read_that_does_not_say_it_was_complete_is_not_trusted` | 升级 _FakeEditor 模拟 sch.list_attributes/sch.move_attribute，对齐 053U 属性通道 fail-closed/跳过已 false 语义并断言 0 次 sys.set_document_source（保留安全本意）。 |
| `tests/test_054_draw_cli.py`（+177/-178） | `tests/test_054_draw_cli.py::test_a_row_already_false_is_not_written_and_the_run_continues` | 升级 _FakeEditor 模拟 sch.list_attributes/sch.move_attribute，对齐 053U 属性通道 fail-closed/跳过已 false 语义并断言 0 次 sys.set_document_source（保留安全本意）。 |
| `tests/test_054_draw_cli.py`（+177/-178） | `tests/test_054_draw_cli.py::test_a_row_the_document_does_not_carry_is_not_already` | 升级 _FakeEditor 模拟 sch.list_attributes/sch.move_attribute，对齐 053U 属性通道 fail-closed/跳过已 false 语义并断言 0 次 sys.set_document_source（保留安全本意）。 |
| `tests/test_054_draw_cli.py`（+177/-178） | `tests/test_054_draw_cli.py::test_a_truncated_page_read_is_never_rewritten` | 升级 _FakeEditor 模拟 sch.list_attributes/sch.move_attribute，对齐 053U 属性通道 fail-closed/跳过已 false 语义并断言 0 次 sys.set_document_source（保留安全本意）。 |
| `tests/test_054_draw_cli.py`（+177/-178） | `tests/test_054_draw_cli.py::test_a_write_that_grows_the_page_past_the_cap_is_not_confirmed` | 升级 _FakeEditor 模拟 sch.list_attributes/sch.move_attribute，对齐 053U 属性通道 fail-closed/跳过已 false 语义并断言 0 次 sys.set_document_source（保留安全本意）。 |
| `tests/test_054_draw_cli.py`（+177/-178） | `tests/test_054_draw_cli.py::test_an_empty_document_is_not_already_either` | 升级 _FakeEditor 模拟 sch.list_attributes/sch.move_attribute，对齐 053U 属性通道 fail-closed/跳过已 false 语义并断言 0 次 sys.set_document_source（保留安全本意）。 |
| `tests/test_068p_flyback_retry.py`（+6/-2） | `tests/test_068p_flyback_retry.py::test_ineligible_page_does_not_attempt_another_placement[attachment]` | guard=attachment 首放已电气连通（离线探针验证），重搜资格 guard 不再强制拒首候选；保留 count==1 与其它 guard 拒绝断言。 |
| `tests/test_145a_walls.py`（+5/-4） | `tests/test_145a_walls.py::test_the_ch340_label_stubs_keep_the_label_side` | RXD 用默认桩长 LABEL_STUB_LENGTH(10)，名称盒软重叠容忍，交叉 census 改 <=6 非退化上限，保留方向/正交与后续几何断言。 |
| `tests/test_145a_walls.py`（+5/-4） | `tests/test_145a_walls.py::test_the_reserved_flag_lane_is_replayed_and_the_page_has_no_crossing` | 保留席位重放、零物理交叉与物理引脚数断言；readability hard_violations 过滤为 5 硬 kind 为空。 |
| `tests/test_530f_gate_tolerance.py`（+32/-66） | `tests/test_530f_gate_tolerance.py::test_a_host_row_over_a_part_is_tolerated_once_and_twice_refuses` | 对齐岛门仅 5 硬 kind 拒、无软帽连坐；保留 5 硬 kind 仍拒断言，非硬项（含编译注入 11 条 text-on-wire）改 tolerated。 |
| `tests/test_530f_gate_tolerance.py`（+32/-66） | `tests/test_530f_gate_tolerance.py::test_a_page_over_the_cap_is_refused_with_its_own_numbers` | 对齐岛门仅 5 硬 kind 拒、无软帽连坐；保留 5 硬 kind 仍拒断言，非硬项（含编译注入 11 条 text-on-wire）改 tolerated。 |
| `tests/test_530f_gate_tolerance.py`（+32/-66） | `tests/test_530f_gate_tolerance.py::test_a_text_overlap_between_boxes_this_compiler_placed_stays_hard` | 对齐岛门仅 5 硬 kind 拒、无软帽连坐；保留 5 硬 kind 仍拒断言，非硬项（含编译注入 11 条 text-on-wire）改 tolerated。 |
| `tests/test_530f_gate_tolerance.py`（+32/-66） | `tests/test_530f_gate_tolerance.py::test_every_electrical_kind_still_refuses_the_page` | 对齐岛门仅 5 硬 kind 拒、无软帽连坐；保留 5 硬 kind 仍拒断言，非硬项（含编译注入 11 条 text-on-wire）改 tolerated。 |
| `tests/test_530f_gate_tolerance.py`（+32/-66） | `tests/test_530f_gate_tolerance.py::test_ten_host_rows_pass_and_eleven_refuse` | 对齐岛门仅 5 硬 kind 拒、无软帽连坐；保留 5 硬 kind 仍拒断言，非硬项（含编译注入 11 条 text-on-wire）改 tolerated。 |
| `tests/test_532_part_visibility.py`（+4/-6） | `tests/test_532_part_visibility.py::test_a_foreign_text_over_a_pin_row_would_be_refused_not_tolerated` | 保留 is_host_printed_row 纯函数断言；text-overlap 非 5 硬 kind 改 tolerated。 |
| `tests/test_532_part_visibility.py`（+4/-6） | `tests/test_532_part_visibility.py::test_the_island_page_delivers_with_an_empty_tolerance_account` | 保留 flyback result.ok 与零 tolerated notes；4 条 pin-text-press 超旧帽 3 改 tolerated 并去旧帽常数钉。 |
| `tests/test_534_soft_floor.py`（+5/-16） | `tests/test_534_soft_floor.py::test_a_measured_page_that_breaks_the_floor_is_named_breach_by_breach` | CH340 实测交叉数 6 降 5，去掉 >=6 死钉保留 >0 交叉与 S-11/S-09 breach 断言。 |
| `tests/test_534_soft_floor.py`（+5/-16） | `tests/test_534_soft_floor.py::test_the_island_gate_refuses_a_page_that_breaks_the_floor` | 软底不再触发编译拒图：注入合成 S-11 breach 后断言仍出候选且无 soft floor 拒因。 |
| `tests/test_664_unflagged_value_rows.py`（+5/-6） | `tests/test_664_unflagged_value_rows.py::test_a_flag_that_is_true_and_did_not_land_keeps_its_own_name` | 升级 _FakeEditor 模拟 sch.list_attributes/sch.move_attribute，对齐 053U 属性通道 fail-closed/跳过已 false 语义并断言 0 次 sys.set_document_source（保留安全本意）。 |
| `tests/test_664_unflagged_value_rows.py`（+5/-6） | `tests/test_664_unflagged_value_rows.py::test_a_row_that_already_reads_false_is_still_confirmed` | 升级 _FakeEditor 模拟 sch.list_attributes/sch.move_attribute，对齐 053U 属性通道 fail-closed/跳过已 false 语义并断言 0 次 sys.set_document_source（保留安全本意）。 |
| `tests/test_664_unflagged_value_rows.py`（+5/-6） | `tests/test_664_unflagged_value_rows.py::test_a_row_without_the_flag_is_neither_hidden_nor_confirmed_visible` | 升级 _FakeEditor 模拟 sch.list_attributes/sch.move_attribute，对齐 053U 属性通道 fail-closed/跳过已 false 语义并断言 0 次 sys.set_document_source（保留安全本意）。 |
| `tests/test_664_unflagged_value_rows.py`（+5/-6） | `tests/test_664_unflagged_value_rows.py::test_one_flagged_row_and_one_unflagged_row_fall_to_the_unflagged_verdict` | 升级 _FakeEditor 模拟 sch.list_attributes/sch.move_attribute，对齐 053U 属性通道 fail-closed/跳过已 false 语义并断言 0 次 sys.set_document_source（保留安全本意）。 |
| `tests/test_aa7_text_model_and_wire_segments.py`（+17/-54） | `tests/test_aa7_text_model_and_wire_segments.py::test_flag_row_callers_pass_rotation_and_build_field_has_other_net_flag_rows` | _al_build_field 只放旗 glyph 实体盒而不再放名称模型行：改断言 glyph 盒在、旧名称模型盒不在。 |
| `tests/test_aa7_text_model_and_wire_segments.py`（+17/-54） | `tests/test_aa7_text_model_and_wire_segments.py::test_gate_violations_split_only_tolerates_capped_host_pin_text_press` | _al_gate_violations_split 仅 _AL_HARD_GATE_KINDS 无软帽：非硬项全 tolerated、硬 kind 全拒。 |
| `tests/test_aa7_text_model_and_wire_segments.py`（+17/-54） | `tests/test_aa7_text_model_and_wire_segments.py::test_part_geom_value_box_covers_host_mpn_and_designator_width` | LW5-SOFT (e2fe3392) 移除 MPN value 宽度膨胀：盒宽改钉 value 文本 51uH 宽度，保留位置/text_boxes/reference 最小宽度断言。 |
| `tests/test_agentadjusted_layout.py`（+7/-5） | `tests/test_agentadjusted_layout.py::test_label_policy_signal_gets_carrier_wire_and_merges_name` | text-overlap 软发现不再当拒因：改无 5 硬 kind 违规断言，保留 module_plan 与网线电气连通断言继续执行。 |
| `tests/test_agentadjusted_layout.py`（+7/-5） | `tests/test_agentadjusted_layout.py::test_local_placement_adjustment_is_recorded_and_bounded` | 文字模型座位 unsat_placement 已删：保留挪位调整断言，res0 改断言不报 unsat_placement 且产出 layout。 |
| `tests/test_agentadjusted_layout.py`（+7/-5） | `tests/test_agentadjusted_layout.py::test_signal_and_rail_layout_passes_readability_and_module_plan` | text-overlap 软发现不再当拒因：改无 5 硬 kind 违规断言，保留 module_plan 与网线电气连通断言继续执行。 |
| `tests/test_single_module_pin_text_gate.py`（+18/-28） | `tests/test_single_module_pin_text_gate.py::test_a_class_over_its_cap_takes_every_line_with_it` | single_module_gate_violations 对齐 5 硬 kind 无帽策略：pin-text-press/text-overlap tolerated，5 硬 kind 仍拒。 |
| `tests/test_single_module_pin_text_gate.py`（+18/-28） | `tests/test_single_module_pin_text_gate.py::test_a_pair_with_no_host_printed_row_refuses` | single_module_gate_violations 对齐 5 硬 kind 无帽策略：pin-text-press/text-overlap tolerated，5 硬 kind 仍拒。 |
| `tests/test_single_module_pin_text_gate.py`（+18/-28） | `tests/test_single_module_pin_text_gate.py::test_every_other_kind_stays_hard_on_this_path` | single_module_gate_violations 对齐 5 硬 kind 无帽策略：pin-text-press/text-overlap tolerated，5 硬 kind 仍拒。 |
| `tests/test_single_module_pin_text_gate.py`（+18/-28） | `tests/test_single_module_pin_text_gate.py::test_the_cap_is_the_island_policy_s_own` | single_module_gate_violations 对齐 5 硬 kind 无帽策略：pin-text-press/text-overlap tolerated，5 硬 kind 仍拒。 |

### 隐藏值 fake 升级细节（054 _FakeEditor，664 经 m054._FakeEditor 共用）

- __init__ 增加可选参数 attr_page_mismatch=False、attr_incomplete=False 与 _attr_live 状态缓存；在 call 的 doc.list 分支前处理 sch.list_attributes / sch.move_attribute（保留既有 unresolved/timeouts 注入）。
- _value_attr_rows() 从 fake 的 document_source 解析 Designator/Name ATTR：只为文档源存在的组件出 Name 值行（value 为 ={Value} 避开 _prints_designator，parentPrimitiveId 为 c-<des> 与 fake geometry() 的 primitiveId 对齐）；valueVisible 为 true/false/null 原样写入（null 仍带键，不算已 false），源缺 valueVisible 字段时行内不放该键以触发真实 unflagged 分支。
- sch.list_attributes 返回 pageUuid/count/attributes/readErrors；attr_page_mismatch=True 抛 _BridgeError(PAGE_MISMATCH)（协议焦点页不符即拒），attr_incomplete=True 返回非空 readErrors 模拟读取不完整。
- sch.move_attribute 校验身份字段；source_write_lands and value_write_lands 为真才更新行 valueVisible 并返回 applied=True、after.valueVisible=False，否则返回 applied=False 与未变 after，供 cli.py 走真实回读 still_visible/unreadable 判定。全程 0 次 sys.set_document_source，各测试断言不回落整页覆盖。
- 旧源码字符串机制专属断言替换：SOURCE_CAP 字节截断/写后膨胀/source_uuid 不符改写为属性通道读取不完整或页不符（value_visibility_unreadable、0 次 move_attribute）与写入未回读确认（source_write_lands=False → value_visibility_still_visible、readBack=differs、不重试）的 fail-closed 检查；valueVisible=null 改为断言不当作已隐藏跳过、实际写并回读确认。

## 3. 变异先红记录（内存钩子，src 零改动）

方法：在 worktree 外临时目录写 sitecustomize.py（sys.meta_path 包装 loader，仅对 boardwise.cli 在子 pytest 进程内把源码字符串内存替换后 compile 执行），经 PYTHONPATH 首位注入调用受控 run-tests；marker 文件证实变异代码在子 pytest 执行。目标测试在干净 run2 均绿、在变异下均红：

- mut1_skip_already_false（BW_MUT_MODE=skip_already_false）：marker=`applied:skip_already_false`，目标 `tests/test_664_unflagged_value_rows.py::test_a_row_that_already_reads_false_is_still_confirmed`，rc=1，汇总行 `1 failed in 5.28s`；变异下失败 nodeids=`['tests/test_664_unflagged_value_rows.py::test_a_row_that_already_reads_false_is_still_confirmed']`，干净 run2 通过=`True`；报错摘录：`>       assert hidden["readBack"] == "already", hidden | E       AssertionError: {'declared': ['R1'], 'channel': "sch.move_attribute with valueVisible=false on the placed part's own `Name` attribute ...ibutes / sch.move_attribute — no whole-page sys.set_document_source overwrite)", 'written': ['R`
- mut2_skip_unflagged_guard（BW_MUT_MODE=skip_unflagged）：marker=`applied:skip_unflagged`，目标 `tests/test_664_unflagged_value_rows.py::test_a_row_without_the_flag_is_neither_hidden_nor_confirmed_visible`，rc=1，汇总行 `1 failed in 5.24s`；变异下失败 nodeids=`['tests/test_664_unflagged_value_rows.py::test_a_row_without_the_flag_is_neither_hidden_nor_confirmed_visible']`，干净 run2 通过=`True`；报错摘录：`>       assert code == 3, printed | E       AssertionError: boardwise draw apply: voltage-divider (2 part(s); nets GND, TAP, VIN) — applied ; E           page    page-created [created by this run] · boardwise draw ; E           project test proj-1 · edge True`
- 变异 1：把 cli.py 的 if row.get('valueVisible') is False: 内存替换为 if False: # MUTATED → 已 false 跳过写断言变红。
- 变异 2：把 cli.py 的 if unflagged: 内存替换为 if False and unflagged: # MUTATED → unflagged fail-closed 拒绝断言变红。

## 4. B 类疑似真回归未改清单（7 个 nodeid，测试 0 字节改动）

- `tests/test_054_draw_cli.py::test_a_zero_candidate_compile_hands_over_the_guarded_manual_route`
  - run2 原文摘录：`` / ``
- `tests/test_054_draw_cli.py::test_draw_compile_refuses_a_circuit_it_cannot_draw`
  - run2 原文摘录：`` / ``
- `tests/test_068p_flyback_retry.py::test_flyback_has_no_new_wire_lead_crossings[False]`
  - run2 原文摘录：`` / ``
- `tests/test_068p_flyback_retry.py::test_flyback_has_no_new_wire_lead_crossings[True]`
  - run2 原文摘录：`` / ``
- `tests/test_068p_flyback_retry.py::test_retry_preserves_partition_and_continuous_returns`
  - run2 原文摘录：`` / ``
- `tests/test_068p_flyback_retry.py::test_three_island_feedback_retry_aligns_unique_return[False]`
  - run2 原文摘录：`` / ``
- `tests/test_068p_flyback_retry.py::test_three_island_feedback_retry_aligns_unique_return[True]`
  - run2 原文摘录：`` / ``

068p 5 个根因分析：
- 离线直接 dc.compile 打印完整 result.failures（probe_068p.py）确认：case()（retry_preserves 与 lead_crossings[False]）ok=False、ncand=0，layout-unsat 由 5 硬 kind 的 wire-through-body 触发（segments[12] 穿 U4 本体盒 [554.5, 259.5, 645.5, 290.5]，近点 (600, 289.5)）。
- three_island_case(True/False)（three_island_feedback_retry[True]/[False] 及 lead_crossings[True]）ok=False、ncand=0，硬冲突含 netlist-partition-mismatch：C10.1/U5.4（COMP 网）与 C10.2/C6.2/R10.2/R5.2/U5.3（PGND 网）被 plan 连成同一导体节点（补偿网 COMP 与功率地 PGND 非声明并短），并伴随 wire-through-body（segments[15] 穿 U4）。LW 删 flyback feedback 递归重搜后初排在预算内只出这 1 个变体且无干净候选。测试本意即验证连通分区与不穿本体，故判 B 原样交回。

054 两个 assert code == 5（实际 0 == 5）根因分析：
- 输入电路将 spec 网 members 改为 [R1.2, R2.9]（R0402 无第 9 脚，物理/电气不存在该脚，测试注释明写应拒绝而非画出）。
- 实测现 draw compile 未走 return 5，返回 rc=0 并写出 0 个候选 cand*.layout.json/svg（r29_evidence/out）。抽查 cand1.layout.json：segments 只有 VIN、GND 短线，labels 仅有挂在 R1 上的 TAP 标签，原 TAP 网 R1.2–R2.1 连接已不存在，非法脚 R2.9 被静默丢弃仍出图。按 brief ④「物理/电气根本画不了的电路而现在产出了候选」边界归 B 原样交回主代理裁定（引脚成员合法性而非文字洁癖）。

## 5. 最终验证汇总行原文

- run2 命令：`E:/boardwise/.venv/Scripts/python.exe tools/swarm_task.py run-tests --repo E:/boardwise/.tmp_wt/lw7_test_fix --mode quick <26 个白名单测试文件>`
- run2 日志：`E:/boardwise/.tmp_aa_evidence/lw/lw7_test_fix_work/run2_after.log`
- run2 汇总行原文：`7 failed, 469 passed, 5 skipped in 92.34s (0:01:32)`
- run2 失败 nodeid（全部为上述 B 类）：
  - `tests/test_054_draw_cli.py::test_a_zero_candidate_compile_hands_over_the_guarded_manual_route`
  - `tests/test_054_draw_cli.py::test_draw_compile_refuses_a_circuit_it_cannot_draw`
  - `tests/test_068p_flyback_retry.py::test_flyback_has_no_new_wire_lead_crossings[False]`
  - `tests/test_068p_flyback_retry.py::test_flyback_has_no_new_wire_lead_crossings[True]`
  - `tests/test_068p_flyback_retry.py::test_retry_preserves_partition_and_continuous_returns`
  - `tests/test_068p_flyback_retry.py::test_three_island_feedback_retry_aligns_unique_return[False]`
  - `tests/test_068p_flyback_retry.py::test_three_island_feedback_retry_aligns_unique_return[True]`
- test_doc_claims 结果行原文：``（exit code=0）
