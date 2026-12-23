# R1 披露与清理交付报告（r1-disclosure-1223）

- 任务：`r1-disclosure-1223`（builder，R1 审查线）
- 分支：`task/r1-disclosure-1223`，worktree：`E:/boardwise/.tmp_wt/r1-disclosure-1223`
- `base_sha`：`774df9879b284ec9a98aeaaf2d5e97fe765c59b3`
- 范围：`unproven_nets` 截断原因分桶 additive 披露、`boardEndpoints` JSON schema 与 SOP 文档、`test_200a` 基线红清理。

## 1. 基线读数（改动前）

| 命令 | 原始汇总行 | 说明 |
|---|---|---|
| `swarm_task.py run-tests --mode quick tests/test_200a_report_integration.py` | `1 failed, 11 passed in 5.79s` | `test_json_keeps_the_three_arrays_and_gains_no_part_list`：`section` 多出 `frontPage`、`questions`，与任务书一致 |
| `swarm_task.py run-tests --mode focused`（`test_be_report_md_1223.py` / `test_068q5_front.py` / `test_068q5_review_flow.py` / `test_rev1223_frontpage_scope.py` / `test_540c_contracts.py` / `test_540c_schema_semantics.py` / `test_board_endpoints_report_1223.py` / `test_review_assets.py`） | `6 failed, 205 passed in 9.86s` | 既有红，非本批改动；见下 |
| `swarm_task.py run-tests --mode quick tests/test_068q5_front.py` | `2 failed, 5 passed in 0.18s` | 两项红：`test_gaps_disclose_dropped_pages_and_unchecked_pcb_drc_without_changing_verdict`、`test_applied_once_selection_waiver_is_not_a_finding_and_keeps_r1_warn`，均为既有 `board_report_section` 给 `report` 加 `reviewScope` 导致快照比较失败（基线 `e000b07`/`774df98` 已有） |

`test_540c_contracts.py` 另外 4 红同为基线环境既有：`test_cli_contract_matches_live_parser_and_check_mode`、`test_cli_contract_help_is_rendered_at_a_pinned_width[40]`、`[80]`、`[160]`（CLI 契约 help 快照与本机输出不一致，未触及 `cli.py`/`contracts/cli/v1.json`）。

## 2. 改动事实

### 2.1 `TRUNCATED_BY_*` 分桶披露

- `src/boardwise/engines/review.py` 新增纯函数 `unproven_truncation_summary(report)` 与 `TRUNCATED_REASON_KEYS`。只读 `report["source"]["unprovenNets"]` 的 `nets`/`reasons`，不改原数据、不改任何 verdict/conclusion 判据。
- 稳定结构（JSON 路径 `board_report.frontPage.unprovenTruncation`，schema `$defs.unprovenTruncation`）：
  - `version`=1、`totalUnproven`、`truncatedTotal`、`truncatedByReason`（固定三键 `truncated-by-duplicate-designator` / `truncated-by-cross-page-designator` / `truncated-by-block-port`，缺项补 0）、`other`（明确 `welded-by-name` 或缺省原因的非截断项）、`unclassified`（未识别原因码兜底，不计入任何截断桶）。
  - 不变量：`truncatedTotal == Σ truncatedByReason`；`totalUnproven == truncatedTotal + other + unclassified`。
  - 省略规则：无 `source.unprovenNets`、无网名、或全部为非截断同名焊接且没有未知原因码（全零）时返回 `None`，`frontPage` 不加键、首屏不输出该行；未知原因码单独存在时仍输出（`truncatedTotal=0`、`unclassified>0`），不静默吞掉。
- `src/boardwise/engines/reviewfront.py`：`front_page(report, drc)` 仅在 summary 非 `None` 时附加 `unprovenTruncation`；`render_front` 在「一分钟审查」中渲染一行（含三桶计数、`other`/`unclassified`、`披露≠逐脚连通已证` 与 JSON 路径）。两处均为 additive，旧/无截断报告输出逐字节不变。`checkup.render_board_report`/`render_report_markdown` 已调用 `render_front`，因此 `report.md`、`board-report.md` 首屏均可见，无需改 `checkup.py`/`cli.py`。
- 未改 parser、`rules/unproven.py`、`core/model.py`、`cli.py`、`checkup.py`；`pcbreview.py` 不需要改。

### 2.2 `boardEndpoints` schema 与文档

- `contracts/json/review-report-v1.schema.json` 新增 `$defs.boardEndpoints` / `boardEndpoint` / `boardEndpointNet` / `boardEndpointCounts`，并在 `pcb_review.boards[].boardEndpoints` 引用；逐项对齐 `core/board_endpoints.py::BoardEndpoint.to_dict()`、`summarize_board_endpoints()` 的真实输出（15 个 endpoint 字段、5 个 `byNet` 字段、5 个 `counts` 字段、`statusText` 两种中文枚举、`owner_kind` 两种枚举、tri-state `plated`、`effective_layer_ids` 为 null 或整数数组）。未加入顶层 `required`，缺省/旧报告仍合法。
- 同时新增 `$defs.unprovenTruncation`，在 `board_report.frontPage.unprovenTruncation` 引用；同样非 required。
- `docs/review-sop.md` 原位更新：§报告阅读的未证明网段落写清 `source.unprovenNets` 原样保留、`board_report.frontPage.unprovenTruncation` 键/桶/守恒/空节全零省略/`披露≠逐脚连通已证`；§审查结论的板外端点条目写清 `pcb_review.boards[].boardEndpoints` 键、schema 位置、Markdown 小节省略条件与「披露≠逐脚连通已证」。
- `tests/test_be_report_md_1223.py` 未改：新增字段只在存在截断的 `frontPage` 嵌套键上出现，未改变其测试报告的形状/字节；其全部断言保持原样并通过。

### 2.3 `test_200a` 基线红清理

- 独立依据：`tasks/review_quality_068q5.md`「读报告」写明 `checkup` 生成的 `board-report.md` 与 `report.md` 共用首页，`report.json` 的 `board_report.frontPage` 给出最多五组重点；`report_front`/`review_questions` 的出处为 `src/boardwise/engines/reviewfront.py::front_page` 与 `src/boardwise/engines/checkup.py::review_questions`，`board_report_section` 在 checkup.py 的 `frontPage`/`questions` 两处调用（约 7416/7431 行）。这两键是 068Q5 起已发布的合同键，不是并行器件表。
- `tests/test_200a_report_integration.py::test_json_keeps_the_three_arrays_and_gains_no_part_list` 仅更新期望键集加入 `frontPage`、`questions`，完整保留 `"parts" not in section and "deviceRows" not in section` 与 `set(report) >= {"unreviewed_parts", "accepted_unknown", "needs_datasheet"}`；新增非恒真断言：`section["frontPage"] == reviewfront.front_page(report, section["drc"])`、`groupCount == len(findings) == 3`、三个风险覆盖原始索引 `[0,1,2]`、`section["questions"] == review_questions(report)` 且两项来源为 `needs_datasheet[0]/[1]`、key 为 `facts`/`marked`。

## 3. 回归与测试读数（改动后）

| 命令 | 原始汇总行 |
|---|---|
| `run-tests --mode quick tests/test_200a_report_integration.py` | `12 passed in 0.40s`（`quick-db74fc1d7d`） |
| `run-tests --mode quick tests/test_r1_disclosure_buckets.py tests/test_200a_report_integration.py` | `42 passed in 0.63s`（恢复后复跑 `quick-a32fa2ed91`；变异前复跑 `quick-240103f3af` 为 `42 passed in 0.77s`） |
| `run-tests --mode focused`（12 个邻域文件：本次两份 + `test_be_report_md_1223` + `test_board_endpoints_report_1223` + `test_068q5_front` + `test_068q5_review_flow` + `test_rev1223_frontpage_scope` + `test_540c_contracts` + `test_540c_schema_semantics` + `test_review_assets` + `test_87d_element_identity` + `test_layer_rules`） | `6 failed, 265 passed in 27.98s`（`focused-1961ec6bc7`）；6 红与基线同名同因，零新增红 |
| `run-tests --mode focused tests/test_069d_doc_claims.py tests/test_188b_low_items.py tests/test_review_stage_delivery.py tests/test_163b_gate_truth.py` | `101 passed in 8.94s`（`focused-8f0f945ebf`；targets 四级全记录，无失败） |
| `run-tests --mode focused tests/test_doc_claims.py tests/test_069d_doc_claims.py tests/test_agent_governance.py` | `150 passed, 2 skipped in 38.21s`（`focused-6764c5fd09`；2 skipped 为既有跳过项，零失败） |
| `run-tests --mode focused tests/test_agent_governance.py` | `23 passed in 35.14s`（`focused-fe11e73f33`） |

注：新测试首次编写时自身有一处测试夹具断言（调用 `render_board_report(baseline)` 后既有 `board_report_section` 给 baseline 添加 `reviewScope`）；已改为只对被测报告做全文快照，生产代码不因此改动。

## 4. 变异验证（cp 备份 + SHA-256 还原；先红后绿）

### 变异 M1：丢掉 `TRUNCATED_BY_DESIGNATOR` 桶

- 目标文件：`src/boardwise/engines/review.py`；备份 `.tmp_r1/mut/review.py.bak`。
- 改前 SHA-256：`387C03CC6CE21C1C3DA24838D15A6EC8B3C974E04489B3F1547C8F334D73FB64`。
- 语义破坏：`buckets = {key: 0 for key in TRUNCATED_REASON_KEYS}` → `buckets = {key: 0 for key in TRUNCATED_REASON_KEYS if key != TRUNCATED_BY_DESIGNATOR}`。
- 失败读数：`run-tests --mode quick tests/test_r1_disclosure_buckets.py` → `26 failed, 4 passed in 0.39s`（`quick-3666e961aa`）。
- 还原：`Copy-Item .tmp_r1/mut/review.py.bak → src/boardwise/engines/review.py`；恢复后 SHA-256 = `387C03CC6CE21C1C3DA24838D15A6EC8B3C974E04489B3F1547C8F334D73FB64`（与备份一致），`git diff --exit-code -- src/boardwise/engines/review.py` 退出 0。
- 恢复后复跑 `run-tests --mode quick tests/test_r1_disclosure_buckets.py tests/test_200a_report_integration.py` → `42 passed in 0.63s`（`quick-a32fa2ed91`）。
- 变异下仍绿的 4 项：`test_empty_or_all_welded_unproven_omits_section_and_changes_no_markdown` 的 4 个参数（无/空/全 welded/缺省原因）；它们钉的是空节省略，不依赖截断桶存在。其余桶计数、守恒、未知兜底、首屏、schema 正反例与负控均有红。

### 变异 M2：`reviewfront` 渲染层把截断计数写死

- 目标文件：`src/boardwise/engines/reviewfront.py`；备份 `.tmp_r1/mut/reviewfront.py.bak`。
- 改前 SHA-256：`57268056E1C94D5154CF3801869798845FE0EA431A5BA0A2EC64D2DD9102AD03`。
- 语义破坏：`truncated = _count(summary.get("truncatedTotal"))` → `truncated = 99`。
- 失败读数：`run-tests --mode quick tests/test_r1_disclosure_buckets.py tests/test_200a_report_integration.py` → `2 failed, 40 passed in 0.66s`（`quick-75727714f5`）。红项：`test_front_page_carries_additive_buckets_and_markdown_discloses_each_reason`（`共 8 个未证明网名，其中截断 6 个` 不成立）与 `test_unknown_reason_codes_fall_back_to_unclassified_and_are_still_disclosed`（`共 1 个未证明网名，其中截断 0 个（无已识别的截断原因）` 不成立）。
- 还原：`Copy-Item .tmp_r1/mut/reviewfront.py.bak → src/boardwise/engines/reviewfront.py`；恢复后 SHA-256 = `57268056E1C94D5154CF3801869798845FE0EA431A5BA0A2EC64D2DD9102AD03`（与备份一致），`git diff --exit-code -- src/boardwise/engines/reviewfront.py` 退出 0。
- 恢复后复跑同命令 → `42 passed in 0.77s`（`quick-240103f3af`）。
- 变异下仍绿的断言（负控说明）：`front["unprovenTruncation"] == expected` 的结构化字段、守恒不变量、`test_disclosure_does_not_change_verdict_conclusion_or_other_sections`（verdict/conclusion/summary/completion/source 不变、其他 section 与基线一致）、省略 4 参数、`test_200a` 12 项、schema 正反例全部保持绿——这符合预期：M2 只破坏渲染数字，结构化字段与不变性负控应保持绿，负责抓它的是渲染计数断言；而 M1 抓桶算术与 schema 键，两个变异分别覆盖不同层次。

## 5. Schema 消费者清单与 Rust 测试

- Rust（本批未自行运行任何 cargo 构建，交 Integrator L2）：
  - `rust/crates/boardwise-core/src/schema.rs`：`schema::tests::every_contract_schema_is_in_the_supported_subset`（约 935 行，列表点名 `review-report-v1.schema.json` 并 `check_schema` 支持子集）、`schema::tests::repository_differential_inputs_validate`（约 947 行 `review-report.json` 对 schema；约 1009 行另按 `review-report-projection` kind 走 `tools/differential.py` 同表）。
  - `rust/crates/boardwise-core/tests/review_element_identity.rs`：`additive_identity_and_old_reports_follow_the_python_contract`（读取 schema 验证旧报告与身份补丁）、`partial_identity_and_layer_sentinel_are_rejected`（读取同一 schema 验证缺键/负层被拒）。
  - `rust/crates/boardwise-core/tests/preview_contract.rs::a_case_input_with_an_overflowing_number_is_refused` 使用 `review-report-projection` kind（间接走 kind→schema 表；负例在解析阶段即拒）。
- Python/tools：`tools/contract_validate.py`（契约校验子集，已在本批测试用于正反例）、`tools/differential.py:95`（`review-report-projection` → `review-report-v1.schema.json`）、`tools/build_differential_fixtures.py:58`、`tests/test_540c_contracts.py`、`tests/test_540c_schema_semantics.py`、`tests/test_87d_element_identity.py`、`contracts/differential/inputs/review-report.json`（旧报告正例，缺省 `pcb_review` 与 `unprovenTruncation` 仍通过）。
- `src/` 生产代码中未发现直接引用该 schema 文件名的消费者（schema 是报告契约，由校验/差异工具与测试读取）。新 schema 仅使用双方都支持的关键字：`$ref`、`type`（含数组）、`required`、`properties`、`items`、`enum`、`const`、`minimum`、`additionalProperties`、`description`。

## 6. 未覆盖项、风险与给 Integrator 的建议

- 未跑 L2 release/L3 full、未跑 cargo；未碰真机与真实工程容器。
- `contracts/cli/v1.json`、`contracts/module-owners.json`、热文件与资产盘点均未改：无新模块、无新 CLI 命令/动作，`review.py`/`reviewfront.py` 仍属既有 owner；无需 dsh-plugin 跟随。
- `test_068q5_front.py` 2 红与 `test_540c_contracts.py` 4 红是基线既有（详见 §1），不在本批白名单内（`checkup.py`/`cli.py`/契约快照禁触），本批未扩大范围修复。
- 给 Integrator：并入本地 `main` 后建议按 §5 在 L2 跑 Rust 点名测试与 Python 受影响回归，并统一更新台账；本分支无需额外胶水代码即可在 `report.md` / `board-report.md` 首屏显示截断披露（见 `INTEGRATOR-NOTE.md`）。
