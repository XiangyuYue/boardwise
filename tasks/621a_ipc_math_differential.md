# 621A — IPC 纯计算合同与 Python/Rust 差分

- 母计划：`tasks/621_review_rust_migration.md`。
- 状态：**实现与聚焦验收完成（工作树）；未接管生产，未跑全量**。
- 完成边界：只做纯函数、版本化合同、公开合成 golden 和差分；不接管生产调用，
  不改 `boardwise` CLI、Finding、verdict、规则判据、draw、daemon、connector 或 DSH。
- 集成属性：shared 跨语言合同批。Python/Rust 是两个实际消费者；旧 15 个 case 的输入、
  expected 和顺序不得改变，新 case 只追加。

## 1. 当前树与保护边界

开工 HEAD 为 `a539358`，主仓有大量其他线未提交改动。`tools/`、`contracts/`、`rust/`、
`tests/test_540c_*` 在本批开工时无工作树修改；不得用 git 恢复任何文件。开始前逐文件
`cp` 备份到 `.tmp_621a/backups/<side>/`，日志/探针放 `.tmp_621a/`。
禁止触碰 `src/boardwise/cli.py`、绘制线文件、真实工程和既有 `tests/fixtures/`。

## 2. 输入合同

新增 kind：`review-math-sample`；输入 schema tag：`boardwise.review-math-sample/1`。
形状示例：

```json
{
  "schema": "boardwise.review-math-sample/1",
  "name": "synthetic IPC arithmetic",
  "queries": [
    {"queryId": "w1", "operation": "required_width_mil", "amps": 3.0},
    {"queryId": "s1", "operation": "required_spacing_mil", "differentialVolts": 500.0}
  ]
}
```

- root 只允许 `schema/name/queries`，三者必填；`name` 与每个 `queryId` 为非空字符串。
- `queries` 保序，允许空数组并投影为空结果；`queryId` 大小写敏感且必须唯一，重复即拒绝。
- operation 只允许 `required_width_mil` / `required_spacing_mil`。
- 宽度查询允许 `queryId/operation/amps/inner/thicknessMil`：`amps` 必填且为 JSON number；
  `inner` 缺省 `false`，`thicknessMil` 缺省 `1.378`，显式值必须大于 0。
- 间距查询允许 `queryId/operation/differentialVolts`，后者必填且为 JSON number。
- 另一种操作的字段不得混入；bool 不算 number。缺字段、未知操作、无关字段、重复 id、
  NaN/Infinity/1e999、非正铜厚均具名拒绝。公开 Python 两函数本身不改。

## 3. 输出合同

输出 schema tag：`boardwise.review-math/1`，形状：

```json
{
  "schema": "boardwise.review-math/1",
  "results": [
    {"queryId": "w1", "operation": "required_width_mil", "value": 53.81831752806748, "displayMil": "53.8"},
    {"queryId": "s1", "operation": "required_spacing_mil", "value": 100.0, "displayMil": "100.0"}
  ]
}
```

- 每个输入恰好一个结果，顺序不变；`value` 是原始 float，超 1000 V 的间距为 `null`。
- `displayMil` 是 `value` 的一位小数字符串；`value=null` 时它也为 `null`。
- `displayMil` 只是差分投影，不是新增生产 Finding 或报告字段。
- 宽度计算、常量和提前返回必须直接对齐 `rules/pcb/ipc.py`；间距保持现有查表顺序、
  `<= high`、负值取绝对值、500–1000 V 外推以及超 1000 V 的 `null`。

## 4. 容差与报告形状

- 唯一容差：`review-math-sample` 中 `operation=required_width_mil` 的结果行，
  `actual.value` 对 `expected.value` 允许 **绝对误差 `<= 1e-9`**。
- `displayMil`、`queryId`、`operation`、结果顺序、spacing 的 `value`、schema 和其他一切字段
  仍按 canonical bytes 精确比较；bool/number 仍严格区分。不得给全局 comparator 加 epsilon。
- Python `tools.differential_compare` 提供新 kind 的匹配/归一化函数：仅在宽度 raw value
  落入容差时，将 actual 的该值替换为 expected 后再做 canonical-byte 比较；超出容差保留原值。
  归一化必须同时核对报告的 case `ok` 与该算法一致，防止 runner 自报假绿。
- `tools.differential.run_cases` 与 Rust `run_cases` 使用同口径。报告行只有新 kind 才附加
  `kind: "review-math-sample"`；旧 case 报告行不新增字段。Rust `CaseResult.kind` 用
  `skip_serializing_if = "Option::is_none"`。
- `_normalized` 只对新 kind 做上述 actual 归一化；expected 不改。旧报告比较路径保持原样。

## 5. 公开 golden

新增一个声明源和两个 case，使用现有 generator、runner 和 manifest，不另建框架：

- `contracts/differential/sources/review-math-samples.json`；
- `review-math-boundaries` → `contracts/differential/inputs/review-math-boundaries.json`；
- `review-math-display-and-defaults` → `contracts/differential/inputs/review-math-display-and-defaults.json`。

边界样例至少含：3 A 外/内层、0/负电流、非默认铜厚、默认 inner/thickness、
负电压差、15/30/150/300/500/1000 V 各档边界及两侧、501 V、超 1000 V null。
展示样例至少含 53.8/140.0/100.2、一个小于正数显示为 0.0、null display。
空数组和非法输入由单元测试覆盖，不另加 case。

旧 15 case 的输入与 expected 必须逐字节不变；case book 仅追加两行，总数变 17。
用现有 15 个已发布输入 + 两个新声明输入调用 `_render`/`_publish` 生成合同产物；
**不得为了本批重跑 `_produce()` 的 checkup/draw producer，也不得重写旧 golden。**

## 6. 文件域

Python/合同侧：

- `tools/differential.py`、`tools/differential_compare.py`、`tools/build_differential_fixtures.py`；
- `contracts/json/review-math-sample-v1.schema.json`；
- 上述 source/input/cases/manifest；
- 新建 `tests/test_621a_review_math_differential.py`，并只更新 `tests/test_540c_*` 中
  当前 15 case/输入清单的活跃断言。

Rust 侧：

- 新建 `rust/crates/boardwise-core/src/review_math.rs`；
- `rust/crates/boardwise-core/src/{lib.rs,schema.rs}` 及两侧 crate 内相邻测试；
- 不新增 CLI 子命令，differential 是唯一进程入口。

文档和总台账由主代理收口，两个实施侧都不改 `tasks/`、`docs/`、`PROGRESS.md`。

## 7. 验收

- Python 负例：缺参数、无关字段、重复 queryId、未知操作、bool、非正铜厚、非有限 JSON；
  空 batch、默认值、结果顺序、null/display、宽度容差内外、spacing 不容差、旧报告无 kind。
- Rust 单元/集成：同一组正负例、canonical number 类型、报告可选 kind、容差内外；
  `cargo fmt --check`、`cargo clippy -- -D warnings`、`cargo test`。
- 真跑 Python/Rust differential + comparator：17/17、双方 `ok=true`、normalized SHA 相同；
  另保留旧 15 case 的输入/expected 不变证据。
- 聚焦 Python：新测试、全部 `test_540c_*`、126C/516 IPC 邻域、owner/layer/doc claims；
  不跑全量，skip 不能当跨语言验收。
- 主代理至少两项 Rust 生产变异：宽度指数/系数、间距边界或超范围；另核容差归一化不能被
  全局放宽。均须先红后 `cp + SHA-256` 恢复。
- 性能只记录同机两侧 differential 墙钟与输出规模，不虚构生产加速比。

## 8. 交卷

写实际命令、汇总读数、17 case 对拍哈希、旧 golden 不变证据、文件 hash、未覆盖项。
没有生产适配、真机、发布或全量结论。621B 必须等主代理验收后另派。

## 9. 验收记录（2026-11-25）

- **合同落地**：第 11 个 differential kind、两个匿名合成 case（25 + 5 条查询）已追加；
  Python 直接调用既有 IPC 函数，Rust `review_math.rs` 实现同一纯计算。没有生产规则调用、
  新用户 CLI、Finding/verdict/schema 改动。
- **Python 主代理终验**：新 621A、全部 540c、126C/516 IPC、owner/layer/doc claims/repo hygiene
  联合 `-n 6 --dist loadfile` → **547 passed in 37.97s**；日志 `.tmp_621a/final-python.log`。
  其中新合同测试 65 项，跨语言进程测试实跑非 skip。
- **Rust 主代理终验**：`cargo fmt --check`、`cargo clippy --workspace --all-targets -- -D warnings`
  均通过；`cargo test --workspace` 合计 **193 passed / 4 ignored / 0 failed**。
  4 项是既有环境语料 ignored，不用于证明 621A；新 kind 的单元/集成和仓库 17 case 均实跑。
- **双侧对拍**：Python/Rust 各 17/17、`ok=true`，normalized SHA-256 同为
  `6643840603f19db157813802b18ecf8af359e7d5bf202cf70bfc87bba9e27833`。
  另有原始值断言：Python actual==golden **17/17**，Rust actual==Python actual **17/17**，
  当前公开语料没有靠容差掩盖差异。比较报告 `.tmp_621a/main-comparison.json`。
- **性能只读数**：同机 Python differential wall **0.265 s**、Rust **0.098 s**；
  报告分别 27723 / 27721 B。仅进程入口微基准，不写成生产审查加速比。
- **旧 golden 防漂移**：`.tmp_621a/verify_old15.py` 实跑确认旧 15 个 id/kind/input SHA/
  expected canonical SHA 全部不变，仅追加两个 review-math case。
- **主代理独立变异**：宽度指数 0.725→0.75 得 **4 failed / 39 passed**；间距 `<=`→`<`
  得 **2 failed / 41 passed**；去掉 JSON float 守卫得 **1 failed**。均先红后 cp+SHA 恢复，
  见 `.tmp_621a/mutations/RESULTS.md`；恢复后才有上述全绿复跑。
- **边界**：未跑 Python 全量、未做真机/发布/生产适配；V3/V4 容器、在线、单/多板和 CBB
  不由纯计算批宣称兼容。621B 仍未开工，须先核实二进制分发与批量适配合同。
