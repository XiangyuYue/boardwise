# Integrator 交接备注（r1-disclosure-1223）

## 合并与集成

- 分支 `task/r1-disclosure-1223`，`base_sha` `774df9879b284ec9a98aeaaf2d5e97fe765c59b3`；交付 commit 见最终 closeout 汇报（实现 `e2d532c`，测试 `ada058a`，证据随后一提交）。
- 文件域均为任务白名单：`src/boardwise/engines/review.py`、`src/boardwise/engines/reviewfront.py`、`contracts/json/review-report-v1.schema.json`、`tests/test_200a_report_integration.py`、`tests/test_r1_disclosure_buckets.py`、`docs/review-sop.md`、`docs/verification/r1-disclosure/**`。未改 `cli.py`/`checkup.py`/`pcbreview.py`/CLI 契约/模块 owner/热文件/资产台账。
- 无新模块、无新 CLI 命令/动作、无 bridge/真机改动：`contracts/cli/v1.json`、`contracts/module-owners.json`、`docs/draw-agent-assets.md` 无需更新，`dsh-plugin` 无需跟随。
- 请 Integrator 统一更新 `tasks/TASKMAP.md` / `PROGRESS.md` / `handoff.md` 的批号索引与状态；本分支不碰这些共享热文件。

## 首屏/报告现状：无需胶水代码

截断披露已经通过现有调用链生效：`cli._derive_checkup_report_sections` → `checkup.board_report_section(report)` → `reviewfront.front_page(report, drc)` 产出 `board_report.frontPage.unprovenTruncation`，`render_board_report` / `render_report_markdown` → `reviewfront.render_front(section, report)` 在「一分钟审查」渲染一行。已由 `tests/test_r1_disclosure_buckets.py` 钉住 `report.md` 与 `board-report.md` 都出现该行且位于「整板阅读顺序」之前，因此不需要改 `checkup.py`/`cli.py` 的任何一行。

（可选，不属于本批验收）如果后续想要与 `boardEndpoints` 后部小节对称的独立附录，可在 `checkup.render_board_report` 的最终渲染处追加一个读取 `report["board_report"]["frontPage"]["unprovenTruncation"]` 的小节（复用 `reviewfront._unproven_truncation_lines`），但不建议本批合并时临时加，以免重复显示。

## 给 Integrator 的 L2 检查清单

1. 亲自复核关键 diff 与变异证据：`docs/verification/r1-disclosure/REPORT.md` §4 记录 M1/M2 的备份 SHA-256、失败计数、还原 SHA-256 与恢复后绿读数。
2. 本地合入 `main` 后跑受影响 Python L2（至少包含本批 12 个邻域文件的 focused 清单与 `tests/test_r1_disclosure_buckets.py`、`tests/test_200a_report_integration.py`）；基线既有红为 `test_068q5_front.py` 2 项（`report` 被 `board_report_section` 加 `reviewScope` 的既有快照红）与 `test_540c_contracts.py` 4 项（CLI help 快照与本机输出不一致），不是本批引入，不要误记为回归。
3. Rust（本批未跑任何 cargo，交 L2）：`review-report-v1.schema.json` 消费者测试为
   - `rust/crates/boardwise-core/src/schema.rs`：`schema::tests::every_contract_schema_is_in_the_supported_subset`、`schema::tests::repository_differential_inputs_validate`；
   - `rust/crates/boardwise-core/tests/review_element_identity.rs`：`additive_identity_and_old_reports_follow_the_python_contract`、`partial_identity_and_layer_sentinel_are_rejected`；
   - `rust/crates/boardwise-core/tests/preview_contract.rs::a_case_input_with_an_overflowing_number_is_refused`（仅使用 `review-report-projection` kind）。
   新 schema 只用了双方支持的 `$ref`/`type`/`required`/`properties`/`items`/`enum`/`const`/`minimum`/`additionalProperties`/`description`，无 `oneOf`/`anyOf`/`patternProperties` 等未支持关键字；请按正常 L2 组件流程运行并记录真实读数。
4. 合入后可关注 `tests/test_doc_claims.py`（本批运行了 `test_069d_doc_claims.py` 101 passed）；SOP 更新为原位正文，未新增指向 `evidence/`/`outputs/`/`.tmp*` 的 Markdown 链接。

## 残余风险与边界

- 分桶只按 `source.unprovenNets.reasons` 的单一主原因码计数（模型 `unproven_reasons` 是 `net -> (reason, detail)`；parser 在重复位号原因后追写块端口 detail 时仍保留主码，这是 `rules/unproven.py::_tail` 已采用的既有口径；分桶不新增第二套 parser 判断）。
- 未知原因码进入 `unclassified` 并在有此类码时输出（即使 `truncatedTotal=0`）；这与「全零省略」不矛盾：全零指没有任何已识别截断且没有未知码。
- `boardEndpoints` JSON schema 为可选声明，Markdown 小节省略条件沿用现有 `checkup._render_board_endpoints_section`（`totalEndpoints==0` 且无 `requiresExternalCircuitEvidence` 网时跳过该板/整节）；本批未改其渲染，也未改 `pcbreview.py`。
- 未覆盖：未跑 L2/L3、未跑 cargo、未碰真机；`boardEndpoints` 的现场实时（live readback）生产者不在本批白名单，schema 按离线 `summarize_board_endpoints` 实际输出定义，但同一共享模块的 live 提取器产出同一 `BoardEndpoint.to_dict()` 形状。
