# B05 — review-read 的呈现层 findings 过滤

> 状态：**主代理独立复验通过（2026-12-13）；B06 可开工**

## ① 前因后果

大工程的外部报告里，`param-rc-cutoff` 之类的 `INFO` 行数量远超真正要读的 `ERROR` / `WARN`，
`review-read --section findings` 一次吐出几十上百行，噪声把结论埋掉。B04 已让 checkup
有持久进度与中断部分产物（472+1 联合验收），但**已落盘的报告**依旧只能全量读。重跑
`checkup` 既慢又会改证据，不能作为读法。B05 因此只动呈现层：在既有 `review-read` 上增加
两个过滤参数，报告、规则、verdict、triage 一个字不动。默认必须零变化——不传参数时
envelope / payload / stdout 与旧实现逐字节相同，也不新增 `filter` 键。

## ② 当前树状态

HEAD `d97ba0d735192a29ae1577bf1420ca8605709a41`，工作树混合未提交（B01–B04 与他线改动同在）。
开工前用 `cp` 备份到 `.tmp_large_project/b05/backup/`，四文件 SHA-256 与任务书逐字一致；
收口 SHA-256：

| 文件 | 开工 SHA-256 | 收口 SHA-256 |
|---|---|---|
| `src/boardwise/cli.py` | `DE4C1C70…0056 5` | `30E59F16…CCFD` |
| `src/boardwise/commands/review.py` | `259982A8…7F443` | `6B204172…BE243` |
| `src/boardwise/engines/reviewread.py` | `AC5D1B7D…AF8766` | `45AAD0FD…939098` |
| `contracts/cli/v1.json` | `868E7431…2821B` | `10A63CFC…01C496` |

本批 hunk 只有三处：`reviewread.py` 新增 `FINDING_SEVERITIES` +
`filter_findings_payload`（`_findings_projection` 之后）；`commands/review.py` 在
`register_review_read_parser` 里新增两个 `add_argument`；`cli.py` 的 import 加一个名字、
`_cmd_review_read` 加参数前置拒绝与投影后的过滤调用。他人 hunk 未碰。

## ③ 文件域与禁触

只改/新建：上述四文件、`tests/test_large_project_review_filter.py`、
`tasks/large_project_b05_review_filter.md`、`evidence/large-project-b05/REPORT.md`。

不碰：`engines/checkup.py`、`rules/`、其他 tests/fixtures（含 `tests/_pcb_cache.py`）、
dsh-plugin/connector、B01–B04 文档、真实工程与 daemon；无 git 写、无删除、无 `git restore`、
无全量 pytest。变异备份与旧树对拍都放在 `.tmp_large_project/b05/`（本批私有 scratch）。

## ④ 交付物与验收

### CLI 合同（冻结）

`boardwise review-read` 新增：

- `--min-severity {INFO,WARN,ERROR}`，默认 `None`；
- `--exclude-rule RULE_ID`（`action=append`），默认 `None`/`[]`，可重复。

两者**仅** `--section findings` 可用：其他 section 携带任一参数 → 参数前置拒绝，exit 2，
报告一个字节不读不写。空/全空白 `--exclude-rule` → 具名拒绝 exit 2。未知 severity 由
argparse `choices` 拒绝（exit 2）。

### 过滤语义（`filter_findings_payload`，纯函数）

- 严重度序 `INFO < WARN < ERROR`（`FINDING_SEVERITIES`）：`INFO` 全留；`WARN` 留
  `WARN/ERROR`；`ERROR` 只留 `ERROR`。比较前 `strip().upper()`，`warn` 按 `WARN` 认。
- 未知或缺失 `severity` 的行**保留**并计 `unknownSeverityKept`，不静默隐藏；非 dict 行同样保留并计未知。
- `exclude_rule` 对 `rule_id` **逐字**匹配（区分大小写）；缺 `rule_id`（或非字符串）不匹配。
- 先判严重度再判规则，故 `before - after == hiddenBySeverity + hiddenByRule`，无一行计两次。
- 只改 `payload.findings` 并追加 `payload.filter`：
  `{minSeverity, excludeRules, before, after, hiddenBySeverity, hiddenByRule, unknownSeverityKept, triageFiltered: false}`。
  `status`、`warning_triage`、`warningsPendingTriage`、`warningsNeedsManual` 原样透传（深拷贝）。
- 输入 payload 与 report 对象均不被修改；默认（两参数皆缺）不调用过滤函数，不加 `filter` 键。

### 验收（全部已跑，读数见 REPORT）

- 新测试 `tests/test_large_project_review_filter.py`：24 passed（默认逐字节对拍 5 个 section、
  4 ERROR+12 WARN+INFO 合成报告 min WARN 剩 16、逐字规则排除、组合/空结果、未知 severity、
  triage 与计数不变、report.json 与四产物 hash 不变、非 findings 段 exit 2、空 rule id exit 2）。
- 聚焦集 253 passed（本批 + 537D 三件 + 540C 合同 + checkup CLI，`-n 6 --dist loadfile`）。
- 默认输出对拍：旧树（备份三文件）vs 新树实跑，findings 段 sha `330703C9…`、verdict 段
  sha `0A3A5FD1…` 两侧相同。
- 变异 3 处，先红后 `cp` 恢复并核 SHA（恢复后 `45AAD0FD…939098`）：过滤改原 payload（2 failed）、
  triage 被过滤（1 failed）、未知 severity 被隐藏（2 failed）。
- 合同用官方生成器 `python -m tools.cli_contract --write` 更新，对备份差异仅 help 文本与两条
  新参数记录；`python -m tools.cli_contract`（无 `--write`）复检 `matches production`。

## ⑤ 纪律与红线

未重跑审查、未改 findings 原始行、未改 summary/verdict/triage、未新增第二套投影、未删宽旧断言、
未 skip/xfail；变异用 `Copy-Item`（cp）备份 + SHA-256 恢复，未用 `git restore`；无 `rm`/`unlink`；
未跑全量 pytest；未碰真实工程与 daemon。

## ⑥ 预算与交卷

子代理预算 35 步/25 分钟。交卷列过滤合同、4+12 实测、测试读数、变异恢复、未覆盖项。
