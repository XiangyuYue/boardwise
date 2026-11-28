# 621B — TrackAmpacity 单规则 Rust 批量垂切

- 母计划：`tasks/621_review_rust_migration.md`；前置 621A 验收见 `tasks/621a_ipc_math_differential.md` §9。
- 状态：**实现与聚焦验收完成（工作树）；默认仍 off，未开放 auto，未跑全量**。
- 边界：只迁 `pcb-track-ampacity` 的 required-width 计算；不改 current parsing、导体归并、
  几何、Finding/severity/mode/verdict、用户 CLI、DSH、draw、daemon/connector。
- 默认仍是 `off`；本批只允许 `off` / `require`，**不开放 `auto`**。

## 1. 已冻结基线与分发事实

- 公开既有夹具 `ProPrj_ROBOT…epro2` + 既有 intent：TrackAmpacity **6 条 ERROR**，
  `checksRun=['pcb-track-ampacity']`、`rulesErrored=[]`，Finding+section+currents canonical SHA-256
  `e50f535cc3e7fc9cf8a1b2511988fb23b3bf50c703d4383579ae1d225480d74f`。
  载荷 `.tmp_621b/off-robot.json`，探针 `.tmp_621b/baseline_robot.py`。
- 两个声明网都是 3 A，所以本样本的 Rust 调用必须是**一个进程、两个查询**（outer/inner），
  不是每层一个进程。多组件/多电流时按唯一 `(amps, inner)` 去重，仍一次规则调用至多一批。
- 开工聚焦基线：**117 passed in 39.70s**（126C/516/621A/540c cross-language）。
- `packaging/boardwise.spec` 的 `binaries=[]`、`pyproject.toml` 只有 Python entrypoint：
  **exe/pip 当前均未携带 Rust**。本批不扩打包；源码 `require` 可发现
  `rust/target/debug/boardwise-cli[.exe]`，其他分发必须显式给 `BOARDWISE_RUST_BIN`。
  不得宣称 exe/pip 默认可用。

## 2. 环境与错误合同

- `BOARDWISE_RUST_REVIEW`：缺省或 `off` 走原 Python；`require` 走 Rust；`auto` 与其他值具名拒绝。
- `BOARDWISE_RUST_BIN`：显式二进制路径；未给时仅源码 debug 路径可作为候选。
- 缺二进制、版本/schema 不符、超时、非零退出、坏 JSON、结果身份/类型/数量/display 不符，
  都抛 `ReviewMathBackendError(ValueError)`，**不得回退 Python**。
- 规则引擎既有 `rules_errored` 机制原样保留：后端失败时该规则具名失败并退出 checksRun，
  不伪造 Finding 或板级通过。直接调用适配器必须能看到具体原因。
- 空查询直接返回、零进程；无数学主体的规则不需要二进制。

## 3. 批量输入输出与进程上限

复用 621A 的 `boardwise.review-math-sample/1` 输入和 `boardwise.review-math/1` 输出。
生产批 `name='pcb-track-ampacity'`，每个 WidthQuery 显式携带：

```json
{"queryId":"w0-outer","operation":"required_width_mil","amps":3.0,"inner":false,"thicknessMil":1.378}
```

- queryId 唯一且保序；输出逐 id 回接，数量、operation、value、displayMil 全部核验。
- value 必须是有限 JSON float；`displayMil == format(value, '.1f')`；null/int/bool/多余字段均拒绝。
- 每次 `TrackAmpacity.check` 至多一个 Rust 进程。先收集所有唯一 amps，再各问 outer/inner；
  `_one_component` 只查表。`off` 保留原 `required_width_mil(amps, inner=not outer)` 逐层调用，
  不改变 monkeypatch 可观察面。
- 上限：4096 queries、4 MiB 输入、30 s 进程超时；超限具名失败，不截断、不部分回答。
- Python 序列化 `allow_nan=False`，subprocess 只用 argv + stdin/stdout，禁止 shell 和临时工程文件。

## 4. Rust 内部子命令

新增内部命令：

```bash
boardwise-cli review-math < input.json > output.json
```

- 无位置参数/flag；`-h/--help` 为 stdout + 0；多余参数为 usage + 2。
- 成功：stdout 为 `boardwise.review-math/1`，stderr 空，exit 0。
- 输入/schema/计算/读取失败：stdout 空，stderr 为 `boardwise.cli-result/1`，
  `command='review-math'`、`error.code='BAD_REQUEST'`，exit 2。
- **不得读取仓库里的 schema 文件**。core 新增 `review_math::project_json`：限制输入字节、
  strict serde 读取、finite 检查、复用 `review_math::project_batch` 的全部语义校验。
  differential 仍走原 schema 闸，二者共用计算与语义实现。
- 不新增第三方依赖，不改 `differential`/`module-import`/`smoke` 既有行为。

## 5. Python 适配与规则接入

新增 review-owned `src/boardwise/rules/reviewmath.py`：

- `WidthQuery`、`ReviewMathBackendError`、`backend_mode`、二进制发现、`rust_required_widths`。
- 严格验证请求和响应；`BOARDWISE_RUST_BIN`/源码发现只返回候选，不存在在执行时具名失败。
- `ipc.py` 在 `check` 入口按唯一电流构造一批；`require` 才把 map 传给 `_one_component`，
  `off` 的调用序、Findings 和异常面逐字保持。不得每条 component 或每层启动进程。
- `contracts/module-owners.json` 登记 `rules/reviewmath.py: review`；owner 活跃计数 165→166。
  适配模块只 import stdlib，保持 review→shared/review 方向，不引 tools、draw 或 CLI。

## 6. 文件域

Rust 侧：`rust/crates/boardwise-core/src/review_math.rs`、`rust/crates/boardwise-cli/src/main.rs`、
`rust/crates/boardwise-cli/tests/` 新批测试；必要时 core 相邻测试。不得改 621A golden。

Python 侧：`src/boardwise/rules/reviewmath.py`、`src/boardwise/rules/pcb/ipc.py`、
`contracts/module-owners.json`、`tests/test_owner_rules.py`、新建
`tests/test_621b_track_ampacity_rust.py`。不得改其他生产模块或既有夹具。

文档/总台账由主代理更新。开始各侧先 `cp` 备份到 `.tmp_621b/backups/<side>/`，
临时探针和日志均放 `.tmp_621b/`。禁止用 git 恢复混合工作树。

## 7. 验收矩阵

- `off`：既有 126C/516 全量邻域不翻转；缺 Rust 二进制也能运行；原逐层函数调用序不变。
- `require` 正例：真实 Rust 二进制的公开 ROBOT Finding+section+currents 与
  `.tmp_621b/off-robot.json` canonical bytes 完全一致；一次进程、两个查询、rulesErrored=[]。
- 合成负例：无主体/空查询零进程；缺二进制、错误路径、`auto`、超时、非零退出、坏 JSON、
  错 schema、错/重 queryId、错 operation、少/多结果、int/null value、错 display、超上限均拒绝；
  引擎失败只记 `pcb-track-ampacity` rulesErrored，不静默 Python。
- 阈值两侧：`min_width + 1e-9 >= needed` 的恰好等于与刚好低于在 off/require 完全同判；
  层内外、UNKNOWN、branch/load-bearing、无轨道、无层定义和未命名导体的 Finding 均不翻转。
- Rust CLI：stdin 正例、null、坏输入、非有限、多余参数、超输入上限；不依赖 cwd/schema 文件。
- 测试：新 Python + 126C/516/621A/540c/owner/layer/doc claims；Cargo fmt/clippy/test；
  跨语言进程测试实跑，不能把 skip 当通过。日常不跑全量。
- 主代理至少两项变异：批调用退化为逐层进程、off 意外走 Rust、响应类型/身份校验删除、
  Rust 间距/宽度或 CLI 错误边界；先红后 cp+SHA 恢复。
- 性能：同一公开 ROBOT，off/require 各 3 次取墙钟与 median，另记进程数和查询数；
  不把单次启动耗时写成生产加速比。若明显回归，保持 off 并如实记录。

## 8. 完成定义与未覆盖

完成只表示「源码开发态可用 `require` 显式选择 Rust，且 Finding 与 Python 一致」。
不表示默认 Rust、auto、exe/pip 已打包、全量通过、V3 真机、多板/CBB/在线额外覆盖。
后续默认切换必须另批处理发布件和 fallback；621C 不在本批启动。

## 9. 验收记录（2026-11-25）

- **垂切落地**：`review-math` stdin/stdout 子命令不读仓库 schema 文件；core 与 CLI 同时执行
  4096 queries / 4 MiB，Python 适配器另执行 30 s 超时。`off` 保留原逐层 Python 调用，
  `require` 每个 `TrackAmpacity.check` 至多一批，空批零进程，`auto` 具名拒绝。
- **Python 主代理终验**：621B/621A/126C/516/540c/owner/layer/doc claims/repo hygiene
  联合 `-n 6 --dist loadfile` → **588 passed in 41.49s**；新 621B **41 passed**，真实二进制
  两项均实跑非 skip。日志 `.tmp_621b/final-python.log`。
- **Rust 主代理终验**：fmt、Clippy 零告警，workspace **206 passed / 4 ignored / 0 failed**；
  `review-math` CLI **8 passed**，4096 接受、4097 拒绝和 4 MiB 边界均走真实进程。
  既有环境语料 ignored 不用于本批验收。
- **完整 Finding 对拍**：公开 ROBOT 的 off/require Finding+section+currents 与冻结基线
  完全相等，SHA-256 均为 `e50f535cc3e7fc9cf8a1b2511988fb23b3bf50c703d4383579ae1d225480d74f`；
  `rulesErrored=[]`，require 实际为 **1 个进程、2 个查询**（outer/inner）。
- **三轮墙钟**：off 0.33194 / 0.31812 / 0.33233 s，median **0.33194 s**；
  require 0.34385 / 0.33924 / 0.34868 s，median **0.34385 s**，小样本约 +3.6%。
  这是单规则+既有读取的总墙钟，不写成加速比；默认仍 off。证据 `.tmp_621b/compare-results.json`。
- **主代理独立变异**：查询上限 `>`→`>=` 得 1 failed；让 off 也走 Rust 得 1 failed；
  删除重复 queryId 请求闸得 1 failed。均先红后 cp+SHA 恢复，恢复后才跑上述全绿。
- **流程与边界**：Python 子代理超过 40 步后停止，主代理补请求侧重复 id 闸并完成验收。
  未跑 Python 全量、未做真机/发布/exe/pip 打包，未开放 auto 或默认 Rust；多板/CBB/在线
  没有因本批获得额外覆盖。621C 未开工。
