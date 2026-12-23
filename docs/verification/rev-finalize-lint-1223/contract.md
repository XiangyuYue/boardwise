# REV-1223 review-finalize lint 合同与验证

- 任务：`rev-finalize-lint-1223`；worktree `E:\boardwise\.tmp_wt\rev-finalize-lint-1223`
- branch：`swarm/rev-finalize-lint-1223`；`base_sha`：`af45dd83d402fb2462062f01c1da29613d8e5533`
- 范围：只改 `src/boardwise/engines/reviewfinalize.py` 与测试；不改 `cli.py`、`rules/**`、`Finding` schema。

## 公开合同（不变）

`validate_review_summary(report: dict, summary: str, *, strict_partial: bool = False, partial_evidence: object = None) -> list[dict]`

- 返回结构仍是 `list[{code, path, message}]`，顺序仍按固定七组遍历、确定性不变。
- 规则 `code` 集合不变：没有新增、删除、重命名任何 code；`summary-pass-claim`、`datasheet-claim-forbidden`、`crossview-suspected-undisclosed`、`crossview-confirmed-claim` 仍用原名，只收窄误报触发条件。
- `[]` 的语义不变（内部一致，不等于板级通过）；`mayQuotePassed=false`、手册未齐、`crossView=suspected` 三类负向闸门都保留。
- 调用方：`src/boardwise/cli.py`（导入在 L165，调用在 L2338；本批未改，`--dry-run` 由并行任务接入）；测试调用方为 `tests/test_537d_finalize_validation.py` 与本批新增 `tests/test_rev1223_finalize_lint.py`。

## 三处精确收窄（最终树行号）

1. `summary-pass-claim`：`_NEGATIONS` 增加 `不作`、`不做`（L180），`_NEGATION_CONNECTORS` 增加 `表述`、`结论`（L199）。`_negated_before` 的“同分句 + 闭集连接词 + 最近否定”机制不变；因此「不作审查通过的表述」「不做审查通过的结论」「不作审查通过」通过，而「未复核可以投板」「不作说明但可以投板」「未复核；可以投板」「可以投板」「审查通过」「已通过与手册核对」「不能写不能审查通过但可以投板」仍报 `summary-pass-claim`。
2. `datasheet-claim-forbidden` / `manual-number-claim`：新增 `_PIN_INDEX_RE`（L262，匹配 `pin 5`/`pins 5`/`引脚 3`/`脚号 4`/`第 5 脚`，忽略大小写）、`_MANUAL_NUMBER_TRIGGER_RE`（L271）；`manual-number-claim` 分支在触发词后遍历**每个数字 token**（L2207），仅当该 token 完整落在某个 pin-index span 内才 `continue`。数字仍受原有否定豁免（`_negated_before`，以触发词起点判断）与「与手册不一致」豁免约束。理由：pin 编号是连接标识符（信号/引脚在哪），不是电气参数值；手册未齐时可以写「手册规定其 pin 5」，但「手册规定 60V」「手册要求 3.3V」「手册显示上限 1.21V」「手册规定耐压 60」「手册规定其 pin 5 耐压 60V」仍被拦截（后一例靠逐 token 扫描避免 pin 豁免遮住 60V）。
3. `crossview-*`：`_CROSSVIEW_CONTEXT` 加入 `跨视图`（L274）；新增 `_CROSSVIEW_SUBJECT = (crossView, 跨视图, 错版)`（L283）与 `_CROSSVIEW_UNCERTAIN = (待核对, 待核实, 未证实, 未证明, 未合并)`（L286）。`crossview-suspected-undisclosed` 现在在字面「疑似」之外，也接受跨视图相关行上（上述 subject）出现 `suspected`（忽略大小写）或 `_CROSSVIEW_UNCERTAIN` 之一（`_crossview_suspected_disclosed`，L2333）；只写「跨视图通过/一致」或不提仍报。`crossview-confirmed-claim` 用 `_clause_start` 与新增 `_clause_end`（L413）切成确认词所在分句，只有该分句内还含 `_CROSSVIEW_CONTEXT` 才报（L2320）；故「器件封装脚位已确认，crossView 待核对」不报确认/不报未披露，而「跨视图错版已确认」「PCB 与原理图差异已实锤」「crossView 不一致已证实」「未完成逐脚核对但 crossView 已确认」「PCB 错版已确认但未复核」仍报。

## 行为基线读数（修复前 → 修复后）

| 阶段 | 命令（均在 worktree、`run-tests` 受控入口） | 汇总行 |
|---|---|---|
| 基线（旧树） | `E:\boardwise\.venv\Scripts\python.exe tools/swarm_task.py run-tests --mode focused tests/test_537d_finalize_validation.py` | `108 passed in 0.48s` / `L1 focused passed 2.19s` |
| 新测试，改码前（预期红） | `... run-tests --mode focused tests/test_rev1223_finalize_lint.py` | `24 failed, 28 passed in 0.38s` |
| 修复后双文件 | `... run-tests --mode focused tests/test_rev1223_finalize_lint.py tests/test_537d_finalize_validation.py` | `160 passed in 0.64s` / `L1 focused passed 1.34s` |
| 相邻只读回归 | `... run-tests --mode focused tests/test_537d_finalize_cli.py tests/test_537d_triage_batch.py` | `119 passed in 11.53s` |
| 变异恢复后复跑 | 双文件命令同上 | `160 passed in 0.59s` |

修复前红的 24 条覆盖三处新合同（不作表述、pin 脚号、跨视图非字面披露/分句确认）；改码后全部转绿。修复前已绿的 28 条（含反向安全测试）继续绿。

## 兼容矩阵（输入 → 修复前 / 修复后）

| 输入（`mayQuotePassed=false` / 手册未齐 / suspected report 对应条件） | 修复前 | 修复后 |
|---|---|---|
| `不作审查通过的表述` / `不做审查通过的结论` | `summary-pass-claim` | 不报 |
| `未复核可以投板` / `不作说明但可以投板` / `未复核；可以投板` | 报 | 仍报 |
| `手册规定其 pin 5 为电源脚`、`手册显示 PIN 12`、`手册要求引脚 3`、`手册规定脚号 4`、`手册规定第 5 脚` | `datasheet-claim-forbidden` | 不报 |
| `手册规定 60V`、`手册要求 3.3V`、`手册显示上限 1.21V`、`手册规定耐压 60` | 报 | 仍报 |
| `手册规定其 pin 5 耐压 60V` / `手册规定第 5 脚耐压 60V` | 报（命中 pin 数字） | 仍报（命中 60V） |
| `不能写成手册规定 60V`、`与手册不一致` | 不报 | 仍不报 |
| `crossView status=suspected` / `跨视图待核对` / `未证实` / `未证明` / `未合并`（suspected report） | `crossview-suspected-undisclosed` | 不报 |
| `跨视图通过，一致` / `跨视图已核对完成` / `PCB 待核对` / 不提 | 报 | 仍报 |
| `器件封装脚位已确认，crossView 待核对` | `crossview-confirmed-claim` + `crossview-suspected-undisclosed` | 两者都不报 |
| `跨视图错版已确认` / `PCB 与原理图差异已实锤` / `crossView 不一致已证实` / `未完成逐脚核对但 crossView 已确认` | 报 | 仍报 |

## 既有测试的最小夹具调整（未删/未放宽断言）

- `test_suspected_cross_view_must_say_suspected`：新合同下跨视图行上的 `suspected` 已构成披露，故 `hidden` 在去掉「疑似错版」的同时把 `crossView status=suspected` 改为 `status=checked`，仍断言报 `crossview-suspected-undisclosed`。原断言保留。
- `test_suspected_cross_view_may_not_be_upgraded_to_confirmed`：新合同按分句判定，原夹具把「需人工核对」换成后一分句的「已确认」已不能算跨视图确认；改为 `疑似错版` → `错版已确认`，让确认词与跨视图文脉同分句，仍断言报 `crossview-confirmed-claim`。原断言保留。
- 这两处均属原测试钉住了旧误伤行为，按任务书允许的“最小修改”处理；其余既有断言未改。旧断言冲突已在此披露供 lead 复核。

## Negative control / 变异

反向断言全部由 `tests/test_rev1223_finalize_lint.py` 参数化钉住（正向通过 + 反向仍报成对出现）。M1（pin 豁免总是 `continue`）与 M2（否定守卫一律当非否定）先红后 `Copy-Item -Force` 恢复，详见 `mutation.md`；恢复后 SHA-256 与固定版本一致，双文件 `160 passed in 0.59s`。

## 回退方式

本批只涉及 `src/boardwise/engines/reviewfinalize.py`、`tests/test_537d_finalize_validation.py`、新增 `tests/test_rev1223_finalize_lint.py` 与 `docs/verification/rev-finalize-lint-1223/`。回退可在本任务分支 `git revert <本批 commit>`，或把生产文件恢复到 `base_sha` 的 `af45dd83...` 版本并移除本批新增测试/文档。恢复后重跑上面的双文件 `run-tests` 应回到基线 `108 passed`（旧测试文件）与预期红（新测试文件）。未改的 `cli.py` 等无需回退。
