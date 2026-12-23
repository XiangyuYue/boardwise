# R2 triage disposition 与 contextHash 自动重开 — 交付报告

批次 `r2-triage-disposition-1223`；分支 `task/r2-triage-disposition-1223`；基线 `774df9879b284ec9a98aeaaf2d5e97fe765c59b3`。合同见同目录 `CONTRACT.md`。

## 1. 改动

- `src/boardwise/engines/checkup.py`：新增 `triage_context_hash`（`boardwise.triageContext/1` 规范 JSON + sha256）、`triage_disposition_problem`（严格六键校验）、`_triage_disposition_classify`、`triage_disposition_summary` / `triage_disposition_summary_active`；`merge_triage_sidecar` 新增可选 `dispositions` 输出，只在形状合法、槽位为可受理三词判决、contextHash 匹配时把 disposition 挂到槽位；report.md 在警告分诊表后渲染「处置披露（disposition）」小节（有效行、`reopenedDispositions`、`invalidDispositions`）。旧无 disposition 路径不产生新键/新小节。
- `src/boardwise/cli.py`：`_completion_body` 计算有效 disposition：`accepted > 0` 且无其他硬闸时把原本的 `complete` 封顶为 `complete-with-open-items`，`verdictWhy` 与 `_review_conclusion` 追加接受子句；`explained/reopened/invalid` 不改 verdict/conclusion。`_apply_warning_triage` 增加可选 `dispositions` 入参并同步槽位（重开/非法/needs-manual 的 disposition 一律从槽位剥掉，只在 summary 披露）；新键 `report.warningDispositionSummary` 与 `report.completion.warningDisposition` 仅在有 disposition 活动时出现。`_cmd_triage` 新增 `--disposition/--by-engineer` 写入与全部拒绝闸；`_load_triage_batch`/`_cmd_triage_batch` 支持行级 `disposition`/`byEngineer`；`checkup` 合并侧车后注入 summary、notes 与控制台行；`review finalize`/`--dry-run` 重算 summary 并与交付报告存储的 summary/completion 计数对拍，不一致报 `triage-disposition-summary-mismatch` / `triage-disposition-completion-mismatch`（exit 1、零写入），dry-run 成功仅在存在 disposition 时附 `warningDispositionSummary`。
- `src/boardwise/commands/review.py`：`register_triage_parser` 增加可选 `--disposition {explained,accepted}` 与 `--by-engineer`（`triage-batch` 是输入文件合同，不加 CLI 旗标）。
- `contracts/cli/v1.json`：官方 `python -m tools.cli_contract --write` 重生成。
- 新增 `tests/test_r2_triage_disposition.py`（8 个测试，全部走真实生产入口）与本目录证据。
- `src/boardwise/engines/reviewfinalize.py` 无需改动（未改，哈希与基线一致）；`docs/review-sop.md`、热文件、`tests/fixtures/`、`rules/**` 等均未触。

## 2. 测试读数

基线（改动前，focused）：`tests/test_063_warning_triage.py tests/test_070_triage_key.py tests/test_537b_triage_manual.py tests/test_537d_triage_batch.py tests/test_537d_finalize_validation.py tests/test_537d_finalize_cli.py` → **268 passed in 14.76s**，0 failed。

实现后：

| 命令（`tools/swarm_task.py run-tests --repo <worktree>`） | 原始汇总 |
|---|---|
| `--mode quick tests/test_r2_triage_disposition.py` | `8 passed in 1.97s`（L0 quick passed） |
| `--mode focused` 上述六文件 + `tests/test_r2_triage_disposition.py` + `tests/test_540c_contracts.py` | `319 passed in 11.19s`（L1 focused passed；0 failed） |
| `--mode focused tests/test_owner_rules.py tests/test_agent_governance.py` | `39 passed in 39.59s`（L1 focused passed；0 failed） |

结果 JSON 在 ignored 的 `.tmp_release_checks/v0.6.9-rc.2/`（最终两轮：`focused-6474b2a8f7` 319 passed、`focused-2b1db55fd2` 39 passed）。

### 2.1 测试覆盖（`tests/test_r2_triage_disposition.py`）

- 旧词表 `TRIAGE_VERDICTS == ("有益","有害","无害")` 原值不变；断言 `TRIAGE_UNJUDGEABLE == "needs-manual"`、`TRIAGE_VERDICT_CHOICES` 四词；旧路径无 disposition 时 sidecar 条目不增键、report 无 `warningDispositionSummary`/`completion.warningDisposition`/report.md 无处置小节、legacy `--json` 无新键、全判完 verdict=`complete`。
- `triage` 参数负例（均 exit 2 且 report/sidecar 字节不变）：accepted 缺 `--by-engineer`、`--by-engineer` 单独传、空白 `--reason`、词表外 `--disposition`（argparse SystemExit 2）、`needs-manual` + disposition。正例：explained 无旗标=actor ai、`--by-engineer`=engineer；accepted+`--by-engineer`=engineer，`--json` 的 `disposition` 与 `warningDisposition` 计数吻合。
- `needs-manual` 双负控：CLI 拒绝且零写入；手改 sidecar 为 needs-manual + 形状合法且哈希匹配的 accepted disposition 后重跑 checkup，仍 `warningsPendingTriage=1`、`warningsNeedsManual=1`、`verdict=complete-with-open-items`、accepted=0、invalid=1 且披露 needs-manual；再以真实 `triage` 触发 `_apply_warning_triage` 与直接调用 `_apply_warning_triage`（仅报告槽位带 disposition）均保持 pending/manual 并剥离 disposition。
- accepted 不涂绿：合成板（仅抬起 datasheet trigger）全判完先得 `complete`；explained 后仍 `complete`、conclusion 仍 `无 ERROR`；accepted 后变 `complete-with-open-items`，`verdictWhy` 与 `summary.conclusion` 含「工程师接受处置」，report.md 有处置小节与理由；公开夹具 `tests/fixtures/ch340_golden.epro2`（只读，前后 SHA-256 一致）离线 `checkup --file` 得 `incomplete`，加 accepted 后仍 `incomplete`、exitCode 3。
- contextHash：同板同 verdict 再跑 `checkup --file`，accepted 保留、reopened=0、verdict 仍 complete-with-open-items；把 verdict 由无害改为有益（不带 disposition），旧 accepted 条目留在 sidecar 但 `reopened=1`、stored/current 哈希不同、槽位 disposition 剥掉、verdict 回到 `complete`，report.md 与 source.notes 披露；再次 checkup 仍 reopened=1。
- 手改非法 disposition 9 种：坏 schema、坏 kind、空白 reason、非 64hex、64 位大写 hex、缺键、多键、accepted+actor ai、非对象 → 均 invalid=1、不计数、disposition 不挂槽位、notes 披露、侧车原样保留。
- `triage-batch`：5 类非法行（accepted 缺 `byEngineer:true`、needs-manual+disposition、byEngineer 无 disposition、非法 disposition 词、byEngineer 非布尔）整批 exit 2 且四文件字节不变；合法混合批（explained 默认 ai / accepted+byEngineer engineer / needs-manual 无 disposition）经 `--json -` 返回 `boardwise.triage-batch-result/1` 正确 applied 与 warningDisposition，pending=1/manual=1，重跑 checkup 保持。
- `review finalize`：基线夹具 dry-run ok=true 且无新键；经生产 `triage` 写 accepted 并重填 summary 后 dry-run ok=true 且 `warningDispositionSummary.accepted=1`；手改 report 隐藏 accepted（删 summary、completion 计数、槽位 disposition）→ dry-run 与实跑均 exit 1，issues 含 `triage-disposition-summary-mismatch` 与 `triage-disposition-completion-mismatch`，六文件字节不变且无 finalize.json；反向手改 sidecar 抹掉 disposition → 同样两 mismatch；仅槽位 disposition 缺失而 report 摘要与侧车一致 → finalize exit 0，以侧车补回槽位 disposition 并签发 finalize.json。

覆盖的真实消费者：① `checkup --file` 离线端到端（公开只读夹具 `ch340_golden.epro2`，sidecar 往返与硬闸）；② `triage` / `triage-batch` + `review finalize --dry-run`（以及一次真实 finalize 签发）。

## 3. 变异验证（均先备份到 `.tmp_r2/mut/`，还原后复测）

源码基线（本批实现后、变异前）SHA-256：`checkup.py` `3B6BE41FE98D83F958CABE86285BCBAC6AF404E347C3091885AB7D1BDFA04670`；`cli.py` `F5D09367237A5A91458C44C2E1F07D811108E895EBA03417B31A2E70E892CEEB`。

| 变异 | 位置与改法 | 结果（`--mode quick tests/test_r2_triage_disposition.py`） | 还原后 |
|---|---|---|---|
| M1 contextHash 恒匹配 | `checkup.py _triage_disposition_classify`：`if disposition["contextHash"] != current:` → `if False:` | exit 1，`1 failed, 7 passed in 2.07s`，红项 `test_context_hash_keeps_and_reopens` | cp 还原，SHA-256 一致，`8 passed in 2.03s` |
| M2 contextHash 恒不匹配 | 同处 → `if True:` | exit 1，`5 failed, 3 passed in 1.52s`（`test_triage_cli_disposition_validation_and_actor`、`test_accepted_caps_verdict_and_incomplete_hard_gate_holds`、`test_context_hash_keeps_and_reopens`、`test_triage_batch_disposition_contract`、`test_review_finalize_detects_disposition_tampering`） | cp 还原，SHA-256 一致，`8 passed in 1.94s` |
| M3 去掉 accepted 的工程师闸 | `cli.py _cmd_triage`：`if disposition_kind == "accepted" and not by_engineer:` → `if False and ...` | exit 1，`1 failed, 7 passed in 6.66s`，红项 `test_triage_cli_disposition_validation_and_actor` | cp 还原，SHA-256 一致，`8 passed in 7.34s` |
| M4 needs-manual 仍 pending 防御失效 | `checkup.py triage_slot_is_closed`：把 `TRIAGE_UNJUDGEABLE` 也当 closed | exit 1，`2 failed, 6 passed in 2.05s`（`test_needs_manual_stays_pending_with_hand_edited_disposition`、`test_triage_batch_disposition_contract`） | cp 还原，SHA-256 一致，`8 passed in 1.97s` |

变异下仍绿的断言解释：M1 只把不匹配分支关掉，不匹配开重开的 `test_invalid_hand_edited_dispositions_are_disclosed_not_counted`（非法形状在前置校验即被拦）与 `test_needs_manual_stays_pending...`（needs-manual 在哈希比较前即判非法）仍绿——它们是先于哈希分支的独立防线；M2 恒不匹配时纯非法形状/needs-manual 判定的用例仍绿；M3 只关单条 CLI 的工程师闸，`triage-batch` 独立 loader 闸仍拦 accepted 缺 byEngineer，因此 batch 测试仍绿；M4 只放开 `triage_slot_is_closed`，在该变异下 `explained`/稳定已有 verdict 的计数测试可能仍绿，但所有断言 needs-manual pending/manual/verdict 的负控红。

还原后最终 focused 复跑：`319 passed in 11.19s`（`focused-6474b2a8f7`），`git diff --check` 无输出。

## 4. CLI 合同（`contracts/cli/v1.json`）

- 生成命令：`$env:PYTHONPATH="<worktree>\src;<worktree>"` 后 `python -m tools.cli_contract --write`（等价于官方 `tools/cli_contract.py`；直接跑脚本会因缺 repo root 在 `tools` 包导入处失败，故用 `-m`）。
- 本批相关预期 delta：`parser.actions[2].choices.triage.actions` 6→8，新增 `--disposition`（`choices=["explained","accepted"]`）与 `--by-engineer`（store_true）；`triage.help` 的 usage 增两可选参数；`--json-path` 仅索引从 5 移到 6。
- **基线快照本就过期**：用基线文件 `.tmp_r2/backup/v1.json` 与 live `build_contract()` 对比得 `live==base False`（改动前就有红）；重生成后 `live==worktree True`。因此重生成还带上了与 disposition 无关的既有快照补更：`bridge` 的 help/epilog、`parts hunt` actions 15→16 及 help、`review` actions 14→15 及 help。它们只是把基线已存在但未入快照的 parser 表面同步进合同，不改任何运行时行为；若 Integrator 只取本批节点而不取这些补更，`tests/test_540c_contracts.py` 会恢复基线红。建议整份接受重生成结果。合同测试 `tests/test_540c_contracts.py` 在最终 319 passed 中全绿。

## 5. dsh-plugin 是否跟

- 单个 `boardwise triage` 未被 dsh-plugin 封装；`boardwise_triage_batch` 被封装，且其 `parameters.entries.items` 目前是 `additionalProperties: false`，只声明 `key/verdict/reason`（`dsh-plugin/src/review-tools.ts:604-625`），因此 DSH 调用方暂时不能透传行级 `disposition`/`byEngineer`。
- 结论：CLI 侧默认行为与旧输出不变，dsh-plugin 不跟不会回归；但若要让 DSH 工具也能记录 disposition，需要后续小批在 plugin 的 item schema 增可选 `disposition`（enum）与 `byEngineer`（boolean）、更新描述与测试并重建 `lib/`。本批遵守白名单未改 `dsh-plugin`。

## 6. 未覆盖维度与残余风险

- live/bridge/真机未涉及、未覆盖、不承诺（`allow_bridge=false`，未调用任何编辑器/daemon）。
- 离线 `.eprj3` 未单独跑本批新用例（沿用既有 063/537d 回归）；多板仅沿用既有回归，未新增多板 disposition 用例（逻辑只按键/槽位，无 per-board 算术）。
- `review-read` 投影（`engines/reviewread.py`，不在白名单）继续复制 `warning_triage` 与 pending/manual 计数，但未新增 `warningDispositionSummary` 字段；disposition 的权威披露在 `report.json`（顶层 `warningDispositionSummary` + `completion.warningDisposition`）与 `report.md`。若 DSH/下游要经 review-read 读 disposition，需另批扩展。
- `contracts/cli/v1.json` 的无关快照补更（见 §4）是集成审查时需要确认接受的范围外 delta；不是行为变化。
- 未改 `reviewfinalize.py`：finalize 一致性检查由 CLI 重算层完成（`_apply_warning_triage` + 存储/重算对拍），`validate_review_summary` 的既有纯函数契约不变。
