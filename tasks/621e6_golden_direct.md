# 621E6 — differential golden 直读（R1 前置，无生产行为变化）

- 状态：任务书，待实施。
- 来源：`tasks/621e_retirement_plan.md` §3/§6。岳已要求继续完成审查线待办；本批只执行方案明确允许预置的 golden 直读，不执行 R1–R4 删除。
- 归属：shared-platform 工具批。不得夹带规则、parser/model、绘制算法、CLI/DSH/connector 改动。

## 1. 完成定义

在 `tools/differential_compare.py` 增加 **golden vs Rust** 模式，直接以
`contracts/differential/cases.json` 的 `expected` 为唯一参照，复核一个真实 Rust
`boardwise.differential-report/1`。它不得 import `tools.differential` 或任何
`boardwise` 生产投影/IPC 实现；R1 删除 IPC Python 函数后，这条复核链仍须可导入、可运行。

建议命令面（旧两位置参数形式必须原样保留）：

```bash
.venv/Scripts/python.exe -m tools.differential_compare \
  --golden .tmp_621e6/rust-differential.json \
  --cases contracts/differential/cases.json \
  --output .tmp_621e6/golden-comparison.json
```

- `--golden` 恰收一个 Rust report；旧模式仍恰收 Python report + Rust report。
- `--cases` 仅 golden 模式使用，缺省为仓库 case book。旧模式传 `--cases` 应作 usage error，
  不静默忽略。
- 新输出使用 `boardwise.golden-comparison/1`，包含 `ok`、`caseCount`、`rustRunner`、
  `rustNormalizedSha256` 与归一化说明；旧 `boardwise.differential-comparison/1` 字段不变。
- golden mismatch：输出比较 JSON，退出 1；全部一致：退出 0。报告/案例书身份不符、
  缺字段、布尔类型错、自报 verdict 与实际不符属于无效输入，不得伪造成一次正常 mismatch。

## 2. 复核语义

对同一 case book 与 Rust report 逐行、同序核对：

1. case 数、每个 `id` 相同；`runner == "rust"`；report/row `ok` 都是 JSON bool。
2. 每行 `expected` 必须与 case book 的 `expected` canonical bytes 相同，防止报告自带另一份金标。
3. `review-math-sample` 行必须带该 `kind`，其他 kind 不得冒用数学容差；宽度仍只允许
   既有 `math_case_ok` 的 1e-9 归一化，其余值与所有非数学 case 严格 canonical bytes。
4. 每行 `ok` 必须由 `actual` 对 **case book expected** 重算并相等；report 顶层 `ok`
   必须等于所有行重算结果的合取，不能只信 Rust 自报。
5. `rustNormalizedSha256` 与旧 `compare_reports` 对同一 Rust report 的规范化哈希一致，
   使新旧链可对拍。旧 `compare_reports()` 与旧 CLI 输出逐字段不变。

## 3. 测试与真实进程验收

新增 `tests/test_621e6_golden_direct.py`，至少覆盖：

- 合成/现有报告 17 case 直读通过；哈希与旧比较器相同。
- 改一条 `actual` → `ok=false` / exit 1；改 case book expected 或报告 expected → 无效输入。
- 改 id、case 数、row.ok、report.ok、math kind → 明确拒绝。
- 数学宽度既有容差正例/反例，spacing/int/bool 不被放宽。
- golden 模式的依赖边界：不 import Python differential/IPC/生产投影。
- 旧两报告 CLI 与 `compare_reports` 既有测试全部保持。

真实进程（先确保 Rust CLI 已构建，skip 不算验收）：

```bash
rust/target/debug/boardwise-cli.exe differential \
  --output .tmp_621e6/rust-differential.json
.venv/Scripts/python.exe -m tools.differential \
  --output .tmp_621e6/python-differential.json
.venv/Scripts/python.exe -m tools.differential_compare \
  .tmp_621e6/python-differential.json .tmp_621e6/rust-differential.json \
  --output .tmp_621e6/cross-language.json
.venv/Scripts/python.exe -m tools.differential_compare \
  --golden .tmp_621e6/rust-differential.json \
  --cases contracts/differential/cases.json \
  --output .tmp_621e6/golden-comparison.json
```

两种比较都必须 `ok=true / caseCount=17`，Rust 规范化哈希相同。聚焦测试至少：
`test_621e6_golden_direct.py`、`test_540c_differential.py`、
`test_540c_cross_language.py`、`test_540c_schema_semantics.py`、`test_540c_workspace.py`、
`test_621a_review_math_differential.py`。不跑全量。

## 4. 兼容矩阵与 negative control

| 维度 | 本批覆盖 | 必须不变 / 不得声称 |
|---|---|---|
| 旧 Python↔Rust 对拍 | 同一 17 case 实跑 | 旧参数、旧输出 schema/字段、旧哈希不变 |
| golden→Rust | 同一 17 case、独立 case book expected | 不信 report 自带 expected/ok；不以 skip 当通过 |
| V3/V4 文件格式 | 沿用既有 17 case，不改 parser | 不新增真实容器兼容承诺，不删除 legacy 输入 |
| 在线/离线、单/多板、普通件/CBB | 未覆盖，本批不读这些输入 | 不借 17 case 宣称真实工程、多板或 CBB 验收 |
| 生产 IPC | 只读差分工具，不改生产 | 不删除 IPC、不改变 auto/off/require、不改变 Finding/verdict |

Negative control：改 actual 必须 mismatch；改 case book 与 report 的 expected 必须拒绝；
删除 golden 的独立 expected 核对、把重算 verdict 改为恒真，两项变异均须先红，随后 cp+SHA-256 恢复。

## 5. 文件域、纪律与交卷

允许：`tools/differential_compare.py`、`tests/test_621e6_golden_direct.py`、
`docs/rust-platform.md`、本任务书；临时与备份放 `.tmp_621e6/`。
禁止：生产 Python/Rust、case book/manifest/inputs、fixtures、其他线文档、git/worktree、
rm/unlink、全量、真机、版本 bump、发布。

子代理最多 35 步/25 分钟。交卷给实际命令与汇总行、17-case 两种比较的哈希、
两项变异红→cp/SHA 恢复、文件 diff 摘要与未覆盖项。主代理随后独立审 diff、
跑关键测试和变异；未完成这些不得把 R1 标为可删除。

## 6. 实施状态（子代理交卷，2026-12-01，待主代理独立复验）

改动文件（均在 §5 允许域内）：`tools/differential_compare.py`（新增 golden vs Rust 模式）、
`tests/test_621e6_golden_direct.py`（新建，43 条）、`docs/rust-platform.md`（新增 §3.5.1）、
本任务书本节。未改生产 Python/Rust、case book/manifest/inputs、fixtures、其他线文档。
备份与日志：`.tmp_621e6/`（`backup/*.orig`、`backup/*.pre-mut` 与 SHA-256 记录）。

真实进程（17 case，全部 exit 0）：

| 命令 | 汇总 |
| --- | --- |
| `rust/target/debug/boardwise-cli.exe differential --output .tmp_621e6/rust-differential.json` | exit 0，runner=rust，ok=true |
| `.venv/Scripts/python.exe -m tools.differential --output .tmp_621e6/python-differential.json` | exit 0 |
| `… -m tools.differential_compare python-differential.json rust-differential.json --output .tmp_621e6/cross-language.json` | exit 0，`boardwise.differential-comparison/1`，ok=true，caseCount=17 |
| `… -m tools.differential_compare --golden rust-differential.json --cases contracts/differential/cases.json --output .tmp_621e6/golden-comparison.json` | exit 0，`boardwise.golden-comparison/1`，ok=true，caseCount=17 |

两侧 Rust 规范化哈希相同：`6643840603f19db157813802b18ecf8af359e7d5bf202cf70bfc87bba9e27833`
（新链与旧链对同一 Rust 报告给出同一个数，可对拍）。

聚焦测试（`--basetemp=.tmp_pt_621e6`，单进程，无 `-n`）：
`test_621e6_golden_direct.py test_540c_differential.py test_540c_cross_language.py
test_540c_schema_semantics.py test_540c_workspace.py test_621a_review_math_differential.py`
→ **289 passed**（新文件 43 条，含真实 Rust 报告直读与哈希对拍）。

Negative control（`cp` 备份 + `sha256sum` 核对恢复，未用 git）：

- 变异 A：删掉独立 case-book expected 核对（判据改 `if False:`）→ 4 红
  （`test_a_rewritten_report_expected_is_invalid_input`、
  `test_a_rewritten_case_book_expected_is_invalid_input`、
  `test_a_report_expected_differing_only_below_the_tolerance_is_still_invalid`、
  `test_cli_golden_mode_invalid_input_exits_two_with_no_document`）。
- 变异 B：重算 row verdict 改恒真 → 9 红（honest mismatch 两条、容差边界、dishonest 一条、
  `test_nothing_but_a_float_width_gets_the_tolerance` 三个参数、spacing 一条、
  `test_cli_golden_mode_mismatch_exits_one`）。
- 两次恢复后 `cmp` 字节一致、SHA-256 `d56bc015e859c830088d3a403c96ce836c9ec81dc8270cbf2cef0a3e2c455116`
  与备份相同，重跑 43 passed。

未覆盖：V3/V4 之外的容器格式、在线/离线/多板/CBB 输入（本批不读这些输入，不得据此宣称
真实工程验收）；未执行 R1–R4 删除；未改生产行为、未跑全量、未做版本 bump。


## 7. 主代理独立验收（2026-12-01）

- 关键 diff 与全部新测试亲审；修正文档对旧链的误述：旧链并非“没有金标”，而是两侧各自对
  case book 金标后再比较报告。新增 golden 直读不改生产行为。
- 聚焦六文件 **289 passed**；独立真实进程重跑 Python/Rust 与两种比较，均为
  **ok=true / caseCount=17**，Rust 规范化 SHA-256 同为
  `6643840603f19db157813802b18ecf8af359e7d5bf202cf70bfc87bba9e27833`。
  文档钉 **60 passed**。
- 父级变异：移除 report 顶层 verdict 复核 → **1 failed / 42 passed**；数学宽度容差改成严格
  bytes → **3 failed / 40 passed**。均 cp 恢复，SHA-256
  `d56bc015e859c830088d3a403c96ce836c9ec81dc8270cbf2cef0a3e2c455116`。
- 状态：R1 前置工具验收完成、未提交未推送；**没有批准或执行 R1–R4 删除**，auto/off/require
  均未改。真实多板、CBB、在线与其他容器不在本批覆盖范围。
