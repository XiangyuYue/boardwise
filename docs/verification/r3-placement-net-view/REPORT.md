# R3 重号第 2+ 副本「并列实例级网络视图」交付报告（`boardwise.placementPinView/1`）

- 批次 / 分支：`r3-placement-net-view` / `task/r3-placement-net-view`。
- worktree：`E:\boardwise\.tmp_wt\r3-placement-net-view`。
- `base_sha`：`d6842f37cd55929c1070687d62ffbdb402c6a80b`。
- 合同文档：`CONTRACT.md`（先落骨架、代码改动前落盘，交付前补全核对）；影响面与机读 L2 目标：`IMPACT.md`、`IMPACT.json`（61 个 targets）；交 Integrator 的越界处理说明：`INTEGRATOR-NOTE.md`。

## 1. 交付内容摘要

1. **模型字段**（`src/boardwise/core/model.py`）：`DesignModel.placement_pin_view: dict[str, list[dict[str, Any]]] = field(default_factory=dict)`（`BoardModel` 继承，每实例独立空 dict）。
   - 键集合精确等于 `duplicate_designators ∪ cross_page_designators`（排除 552 `merged_units`、普通单放件、`cross_board_designators`、CBB 块端口截断），按位号升序；实例列表按 board 内 placement 遍历顺序（与 `duplicate_placement_flags` 严格同序）。
   - 实例封闭 7 键：`instanceKey`、`designator`、`pageUuid`、`inNetPins`、`pins`、`addIntoBom`、`convertToPcb`；`pins` 每项封闭 3 键 `{number, name, net}`（NC/无网名 `net=None`，与 `Pin.net` 一致）。
   - `pins` 直接取该 placement 自身的 `placed` 引脚展开 + 其 cluster 的 `labels`/`uf`/`nc_set` 解析结果，**不从 `model.nets`/`net.pins` 反推**。
2. **`inNetPins` 定义**：实例属于解析器 `kept` 集合（`placement in kept`，非 552 重号即首放置实例），其非 NC 命名脚允许写入 `net.pins`。精确单向关系：`inNetPins == True and pin.net is not None` ⇒ `(designator, number) ∈ model.nets[pin.net].pins`；被截断副本 `inNetPins == False` 且**从不向 `net.pins` 贡献成员**（即使副本脚与首放置同网名，`net.pins` 中同元组也只来自首放置且不重复）。
3. **`instanceKey` 唯一性**：优先取 `Unique ID`（strip 非空），否则取 `inst.record_id`（strip 非空）；为空或与本板已分配键冲突时追加确定性后缀 `#2`/`#3`…（空 base 用 `placement@<pageUuid>`）直到板内唯一。实测同 `Unique ID`、自然键撞上生成后缀（`K`/`K#2` 冲突链）、缺 `Unique ID`、同时缺 `Unique ID` 与 COMPONENT envelope `id` 均不覆盖副本。
4. **纯函数**（`src/boardwise/engines/review.py`，既有函数零改动）：
   - `placement_pin_view_summary(view_or_model)`：接受 `DesignModel`/`BoardModel`、`ProjectModel` 或 `.placement_pin_view` `dict`；空视图返回 `None`；返回全新 JSON-native 结构（修改返回值不影响模型）；含 `version=1`、`contract="boardwise.placementPinView/1"`、规定 `note`、计数汇总与逐位号 `byNet: [{net, keptPins, droppedPins}]`（`net=None` 组固定排最后；`pinRef` 含 `boardUuid`：单板/dict 输入恒 `""`，`ProjectModel` 聚合填各板 uuid）。
   - `render_placement_pin_view_markdown(summary)`：纯函数输出 Markdown 小节（无 summary 返回 `""`）。
5. **报告与 Markdown 挂载**（`src/boardwise/cli.py` 最小 additive hunk）：
   - `report["board_report"]["placementPinView"]`：在 `_derive_checkup_report_sections` / `_write_checkup_report` 中以 keyword-only 可选参数 `placement_pin_view` 挂载（默认 `None` 时深拷贝保留已持久化键，供磁盘 re-gate 路径使用）；`_cmd_checkup_run` 首次 `_write_checkup_report(..., placement_pin_view=model)` 显式传入模型。
   - `board-report.md` 与 `report.md`：在 `_write_board_report`（成功分支）与 `_write_checkup_markdown` 经 `_append_placement_pin_view_markdown` 末尾追加小节；无 `placementPinView` 时与 `checkup.render_board_report` / `render_report_markdown` **逐字节相等**（已实测断言）。
   - 未改 `engines/checkup.py`（不在白名单），未改 argparse/退出码/`contracts/cli/v1.json`，未改 `contracts/json/review-report-v1.schema.json` 与 `contracts/differential/**`，未改 `rules/**` 与 `contracts/module-owners.json`，未新建 `src/boardwise` 下任何模块。

## 2. 关键实测事实（tracked 公开夹具 DCDC）

- `tests/fixtures/DCDC-12V9V转5V3V3_2026-09-27.epro2`（git tracked）解析后 `placement_pin_view` 键 `["100NF", "10UF"]`；`100NF` 4 个实例 `instanceKey = [gge11, gge15, gge21, gge22]`、`inNetPins = [True, False, False, False]`，各自 pin1 网名精确为 `["GND", "NET1", "VCC", "VCCA"]`、pin2 为 `["+12V", "NET2", "GND", "GND"]`。
- 同时 `("100NF", "1")` 仍只出现在 `model.nets["GND"].pins`，不在 `NET1`/`VCC`/`VCCA` 的 `net.pins` 中，且这些网仍在 `unproven_nets` 中（原因 `truncated-by-duplicate-designator`）。截断仍在、按网 UNKNOWN 拒判不变，而被丢弃副本的真实 pin→net 归属不再丢——本批的核心正交目标。

## 3. 实测测试命令与原始汇总行（全部经 `tools/swarm_task.py run-tests`，Worker 未跑 L2/L3/full）

### 3.1 改动前基线（`base_sha` 未改时）
- L1 基线批 A（7 文件：`test_sh1223_dup_flags.py`、`test_rev1223_dup_bom_rule.py`、`test_105`、`test_107`、`test_552`、`test_r1_disclosure_buckets.py`、`test_200a_report_integration.py`）→ `143 passed in 44.93s`（`L1 focused passed 46.88s`，`focused-e37a97b872`，exit 0）。
- L1 基线批 B（13 文件：`test_040`、`test_040b`、`test_038q18`、`test_154`、`test_185`、`test_025d`、`test_545`、`test_540c_contracts.py`、`test_540c_schema_semantics.py`、`test_checkup_cli.py`、`test_189b_mid_pack.py`、`test_owner_rules.py`、`test_agent_governance.py`）→ `428 passed in 241.75s (0:04:01)`（`L1 focused passed 242.61s`，`focused-c916543643`，exit 0）。

### 3.2 改动后 Worker 自测（L0/L1）
- L0 `quick tests/test_r3_placement_net_view.py`（新测试最终版）→ `16 passed in 0.88s`（`L0 quick passed 1.57s`，`quick-cac6fe7b67`）。
- L1 focused 批次 1（17 文件：新测试 + `sh1223`/`rev1223`/`105`/`107`/`552`/`038q18`/`040`/`040b`/`041`/`553`/`large_project_duplicate`/`657`/`enet`/`189a2`/`563`）→ `296 passed in 55.87s`（`L1 focused passed 56.62s`，`focused-4e5d2a652f`）。
- L1 focused 批次 2（22 文件：报告/Markdown/verdict/triage/schema/contracts/owner/治理/`test_011d`/`test_069d`/`126d`/`537c` 调用方）→ `726 passed in 252.70s (0:04:12)`（`L1 focused passed 253.63s`，`focused-a1b3e818d6`）。
- L1 focused 批次 3（23 文件 compare/digest/crossView/NC/CBB/621d3/621d6 等）：无 Rust 二进制时整轮 `68 failed, 603 passed, 9 skipped in 68.15s`——68 个失败**全部**在 `test_621d3_design_connectivity.py`（39）与 `test_621d6_pcb_board.py`（29），错误均为 `ReviewMathBackendError: BOARDWISE_RUST_REVIEW=require runs the Rust review-math backend, and no binary is there`；其余 21 个非 Rust 文件全过。设置 `BOARDWISE_RUST_BIN=E:\boardwise\rust\target\release\boardwise-cli.exe` 重跑 `621d3`+`621d6` → `9 failed, 74 passed, 8 skipped in 4.66s`（`focused-f6c2bd06d0`，59 个原环境失败恢复通过，余下为下文越界锚哈希项）。
- L1 focused 621 模型系 9 文件扫描（`BOARDWISE_RUST_BIN` 指主仓二进制）→ `20 failed, 312 passed, 21 skipped in 21.73s`（`focused-c536619cd0`；其中 19 个为 A 类 `asdict` 锚哈希红、1 个为 B 类既有 `d7` 基线红，见 §5）。
- 最终 L1 focused 关键确认批（11 文件：`test_r3_placement_net_view.py`、`test_sh1223_dup_flags.py`、`test_rev1223_dup_bom_rule.py`、`test_105`、`test_107`、`test_552`、`test_r1_disclosure_buckets.py`、`test_200a_report_integration.py`、`test_540c_schema_semantics.py`、`test_owner_rules.py`、`test_agent_governance.py`）→ `337 passed in 81.03s (0:01:21)`（`L1 focused passed 81.78s`，`focused-2db32c4b75`，exit 0）。
- 反抖动复验：修复 `test_i2` Markdown 对比跨秒 `generatedAt`（`report.md` 内含 `- 生成时间：...`）后，连续 3 次 `quick tests/test_r3_placement_net_view.py tests/test_sh1223_dup_flags.py` 合跑均 `23 passed`（3.39s / 4.36s / 3.37s，随后另有 4 次合跑亦全部 `23 passed`）。

## 4. 变异验证（≥2，实际执行 3 组；cp/`Copy-Item` 备份 + SHA-256 核对恢复，未用 `git checkout`/`restore`）

### 变异 ①：105 截断守卫退回方案甲污染（`net.pins` 写入 dropped 副本）
- 变异点：`src/boardwise/parsers/schematic.py` 主成员循环内 `if placement not in kept:`（带 `# 107:` 注释上下文定位的那一处）改为 `if False:`。
- 结果（`run-tests --mode quick tests/test_r3_placement_net_view.py`）：`5 failed, 11 passed in 0.95s`（`quick-670de49de9`，`result.json` failed=5/passed=11）。
- 变红的 5 个测试：`test_i1_net_pins_unpolluted_and_dropped_pin_net_orthogonally_visible`、`test_i1b_same_net_dropped_copy_never_duplicates_net_pins_member`、`test_i2_unproven_and_run_review_identical_with_or_without_view`、`test_i4_cross_page_and_mixed_repeats_in_board_domain`、`test_tracked_dcdc_fixture_recovers_all_four_100nf_placements_without_pollution`。
- 哪些断言在此变异下仍绿：其余 11 个测试整函数通过（含 `test_i3` 无重号省略、`test_i4_552` 多单元、`test_i4_instance_key` 键唯一、`test_i4_assembly` 装配三态等）；并且 `test_i1` 内部后半段的 view `pins`/`inNetPins` 断言本身并不因 `net.pins` 污染而错（正交性所在——它是被前半段 `net.pins` 不污染断言拦截而红的）。
- 恢复：`Copy-Item` 从 `.tmp_r3/mut/schematic.py.pre_mut1` 还原，SHA-256 前后一致 `143e009cc2828d965feb06d1674f6813471acca405fed00febf66ade671e7dcd`；复跑同命令 `16 passed in 0.86s`（`quick-f6e7d23317`）。

### 变异 ②：新视图漏掉被截断的非 kept 副本
- 变异点：`src/boardwise/parsers/schematic.py` 的 `_placement_pin_view_for_board` 内层循环加入 `if placement not in kept: continue`（只保留 kept 实例进视图）。
- 结果：`12 failed, 4 passed in 0.95s`（`quick-6cd358b6c7`，`result.json` failed=12/passed=4）。
- 变红的 12 个测试：`test_i1_net_pins_unpolluted_and_dropped_pin_net_orthogonally_visible`、`test_i1b_same_net_dropped_copy_never_duplicates_net_pins_member`、`test_i2_cli_report_verdict_markdown_and_schema_stay_consistent`、`test_i2_regate_preserves_persisted_placement_pin_view_by_deepcopy`、`test_i4_cross_page_and_mixed_repeats_in_board_domain`、`test_i4_multi_board_models_keep_board_domains_and_cross_board_names_out`、`test_i4_instance_key_collision_chain_missing_uid_and_missing_record_id`、`test_i4_assembly_tri_state_aligns_with_1223_flags_and_summary_counts`、`test_i4_summary_and_view_immutability_and_two_consumer_equivalence`、`test_cbb_block_port_truncation_is_not_mixed_into_placement_view`、`test_i5_json_roundtrip_closed_keys_and_schema_accepts_real_report`、`test_tracked_dcdc_fixture_recovers_all_four_100nf_placements_without_pollution`（覆盖实例数、副本 pin→net 明细、守恒计数、报告小节与两消费者等价断言）。
- 哪些断言在此变异下仍绿：恰为 4 个不依赖 dropped 实例明细的正交测试——`test_i2_unproven_and_run_review_identical_with_or_without_view`（`net.pins`/`unproven`/`run_review` 在视图少列副本时同样不变）、`test_i3_no_duplicate_model_omits_key_and_keeps_markdown_byte_identical`（无重号本就无 dropped 实例）、`test_i4_552_multi_unit_is_excluded_and_never_truncated`（只查 552 排除与 `net.pins`）、`test_i4_enet_and_per_page_merge_keep_empty_view_and_omit_report_key`（只查空视图路径）。这正说明它们与正交视图测试互补而非重复。
- 恢复：`Copy-Item` 从 `.tmp_r3/mut/schematic.py.pre_mut2` 还原，SHA-256 前后一致 `143e009cc2828d965feb06d1674f6813471acca405fed00febf66ade671e7dcd`；复跑 `16 passed in 0.86s`。随后正式交付前源码亦未再改。

### 变异 ③：报告在无重号/空视图时也强制写入 `placementPinView` 空节
- 变异点：`src/boardwise/cli.py` 的 `_derive_checkup_report_sections` 把 `if isinstance(section, dict) and isinstance(ppv_summary, dict) and ppv_summary:` 改为无条件写入 `ppv_summary` 或 `{"version": 1, "designators": []}`。
- 结果：`3 failed, 13 passed`（`quick-1abedfda67`，`result.json` failed=3/passed=13）。变红 3 个：`test_i2_cli_report_verdict_markdown_and_schema_stay_consistent`、`test_i2_regate_preserves_persisted_placement_pin_view_by_deepcopy`、`test_i3_no_duplicate_model_omits_key_and_keeps_markdown_byte_identical`（I3 省略负控与 I2 基线对比精确拦截）。
- 哪些断言在此变异下仍绿：13 个不检查「无重号报告必须无此键」的视图/模型测试全绿（含 `test_i1` 全部 `net.pins` 断言、`test_i4` 矩阵视图断言、`test_i5` schema 开放对象校验——说明现有 schema 本身允许多余键，省略负控完全由 `test_i3` 等本批测试守住）。
- 恢复：`Copy-Item` 从 `.tmp_r3/mut/cli.py.pre_mut3` 还原，SHA-256 前后一致 `7e86813f327584ebd0cccf69aec4fe0137ae338107a745a451266571c5b71b6b`；恢复后测试全绿（后续最终 L1 亦 `337 passed`）。

## 5. 越界未改测试红清单与 worktree 环境项（Worker 全部零越界修改）

- **A 类（本批 `asdict` 新增键移动、且旧钉在 `base_sha` 已偏离的越界锚哈希，19 个 nodeid / 4 个文件）**：`test_621d3_design_connectivity.py`（5）、`test_621d4_pcb_design_library.py`（5）、`test_621d6_pcb_board.py`（4）、`test_621e2_auto_model.py`（5）。精确 nodeid、常量行号、旧钉 SHA-256、`base_sha` 实测 SHA-256、本批后新 SHA-256 与「去新键即精确复原 base 哈希 + 递归剥字段模型全等」证明见 `INTEGRATOR-NOTE.md` §1 与 `IMPACT.md` §4.1。摘要：`ROBOT` 钉 `be8e59fd…` / base `6ec72fa8…` / 本批 `ac3b782e4d1c0031f961004214bec1f0276805def170992bd176e198c7176ec1`；`LLC` 钉 `915d6a16…` / base `ea28b524…` / 本批 `c815b2a4a4ec7cd7aded5b3dd7dc793501ad67677bfadc984d938ff41ea9dd80`；`SECOND` 钉 `ba1f81d4…` / base `feed7d12…` / 本批 `2f885f3f2bb3201abed20d90e61ee635038068989caf68388ce967ab37d11890`。
- **B 类（已证 pristine 与 current 哈希完全相同、与本批零移动的既有基线红，1 个 nodeid）**：`tests/test_621d7_voltage_spacing_rule.py::test_the_robot_fixture_is_byte_identical_in_both_modes`（pin `55ef17c4…`，pristine 与 current 均实测 `3d47baad4aa9784805bc0611604db8fce7599f967427a071e269df6fc44fc1bc`）。
- **`tests/test_540c_differential.py` 预检 CRLF 拦截（未启动测试）**：worktree `core.autocrlf=true` 把 3 个 `drawapply/*.json` checkout 成 CRLF，与 `contracts/differential/manifest.json` 的 `sources` LF 哈希不符（3 个完整期望/实际 SHA-256 见 `INTEGRATOR-NOTE.md` §4）。只读 `release_preflight.check` 在**主仓 `E:\boardwise` 返回 `[]`**。Worker 未改 fixture、未绕过 `run-tests` 直调 pytest；`IMPACT.json` 保留该文件供 Integrator 在主仓 L2 跑。其余 `540c_contracts` / `540c_schema_semantics` 均绿。
- 之外，在 `l2_python_targets` 已执行的 L0/L1 范围里，**没有其它因本批改动新增的越界既有测试红**。

## 6. 红线遵守与边界声明

- 所有文件读写、`pwsh` `workdir` 均限定在任务 worktree；未修改主仓 `E:\boardwise` 任何文件（仅只读读取其 fixture/二进制路径做哈希与预检核对）。
- 全程 `BOARDWISE_NO_AUTO_DAEMON=1`，未连接、未杀、未改主仓任何 bridge daemon（未使用 bridge/真机）。
- Git 仅 `git add <具体文件>` 小批 commit；未用 `git add -A/.`、未提交 `.boardwise-task.json`、未用 `--no-verify`、未切分支/merge/rebase/push、未用 `checkout --`/`restore`/`reset --hard`/`clean`/`stash`。
- 零删除文件操作（变异备份与原文件备份均放 gitignored `.tmp_r3/`，未删任何文件）。未启动常驻 daemon/watcher/后台 pytest 进程。
- 开发过程自检修正（诚实披露）：首轮 L0 因测试文件写入脚本拼接错误产生语法错误（未改生产代码），随后修正为正常 Python 源码；测试首跑 3 处测试自身假设偏差（`BoardModel`/`dict` `boardUuid` 一致性已通过改生产 `review.py` 令两者一致、`byNet` 空组索引、`_merge_schematic_models` 返回 `ProjectModel` 容器与 `warning_triage_note` 内嵌 `--out` 路径）均修正并转绿；另发现并修复了 `report.md` 含 `generatedAt` 时间戳导致的跨秒偶发对比失败（改同 payload 内存渲染对比，连跑验证无抖动）。无范围漂移、未改宽断言、未 skip/xfail。
