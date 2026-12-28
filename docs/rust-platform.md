# Rust 迁移平台：构建、差分与派单边界（540C）

## 1. 当前范围

`rust/` 是一个最小 Cargo workspace，只有两个 crate：

- `boardwise-core`：语言中立 JSON 投影、LayoutPlan 几何哈希、`contracts/json`
  输入 schema 校验（`src/schema.rs`，`tools/contract_validate.py` 的移植）、
  结构化 CLI envelope、`.epru` 行框/库投影，以及 621 系列已验收的 IPC 数学、
  copper geometry 与 PCB declarations 模型切片；
- `boardwise-cli`：`differential` / `smoke` / `module-import`，以及生产适配使用的
  `review-math` / `geometry` / `model` stdin/stdout 进程边界。

它不是现有 `boardwise` Python CLI 的替代品，也不连接编辑器或 daemon。翻译边界是
**逐批批准的垂直切片**：EPRU 行框与库投影、IPC 纯计算、621D1 的两类几何消费者和
621D2 的 declarations、621D3 的 connectivity、621D4 的原始库+design 与 621D6 的
  declarations+library+design 单板合批已接入；621D5 的原文流仅作显式差分 API，生产固定
  canonical。完整审查编排、容器一致性裁决、ProjectModel、布局/布线算法仍不翻译。
容器读取（`load_epru_text` / `.epro2` / `.eprj3` 解包、`project2.json`）与 Python CLI
命令面也不接管。不引入 PyO3、WASM 或 Node native addon。

## 2. 工具链与构建

需要 stable Rust、`rustfmt`、Clippy 和当前 target 的完整本机链接环境。Windows 的
`x86_64-pc-windows-msvc` 除了 Rust 标准库，还需要匹配的 MSVC CRT 与 Windows SDK
import libraries；只看到 `cargo --version` 成功，不能证明链接环境完整。不得混用
MinGW 与 MSVC CRT 来制造通过结果。工具链安装或全局配置变化必须另行取得批准。

在仓库根执行：

```bash
cd rust
cargo fmt --check
cargo clippy -- -D warnings
cargo test
```

`Cargo.lock` 随 workspace 固定依赖解析；`rust/target/` 是可再生构建产物，不进入提交。
测试包含 core 单元测试与 CLI 进程测试，覆盖参数、stdout/stderr JSON envelope、
退出码、错误形状和仓库差分 case。

## 3. Python/Rust 差分与 golden

`contracts/differential/` 只使用既有公开夹具或匿名合成输入。生成器会清理时间戳和
机器路径；来源、输入与 case book 的 SHA-256 记录在 `manifest.json`。不要在变更无关
业务输出时顺手再生成 golden。

仓库 case book 当前有 **17 个 case**：review 投影、layout 几何、module compile 投影、
page compile 投影、lint 投影，加上六组各两个 case 的 kind——`epru-stream-sample` 是
**记录流投影**（`.epru` 记录逐个翻译成 JSON，不做任何库合并），`symbol-library-sample`、
`device-library-sample`、`footprint-library-sample` 三组才是**库投影**，
`footprint-declared-sample` 是**声明解析投影**（不是库投影：它不产库表，只回答一个字段
声明了什么），621A 新增的 `review-math-sample` 是 **IPC 纯计算投影**。六组各自
「一个 kind、两个 case id」：kind 决定 schema 与投影，id 决定输入名与 case 行。
`symbol-library-sample` 的输入多带一个 `pinKey`（`zIndex` 对 V3 `.epro2` 的 `e<zIndex>` 寻址，
`pin_id` 对 eprj3 行自身 `id` 寻址），两台风扇都会从同一份 `text`+`pinKey` 推出同一份
`boardwise.symbol-library/1`。`device-library-sample` 的输入**只有 `text`**（不发 `pinKey`），
输出 `boardwise.device-library/1`，合并语义对齐 Python 的 `_collect_device_meta`：每个
文档的首个 `META` 生效，重复 uuid first-wins，只有模型可见字段不同才计入
`conflicting_documents`。`footprint-library-sample` 的输入同样**只有 `text`**，输出
`boardwise.footprint-library/1`，形状只有 `schema` 与 `footprints`（uuid → 封装标题），
**没有 `stats`、也没有冲突计数**——它是 `_collect_footprint_titles` 的查表，不做差异判定：
`FOOTPRINT` 文档的首个 `META` 生效，重复 uuid first-wins，**空标题也占位**（先到的空串
挡住后来的标题），字面 `"null"` 标题原样保留（DEVICE 属性值那条排除规则在这里不适用）。
`footprint-declared-sample` 的输入是 **`text` 加 `value`**：`text` 是一份 `.epru` 记录流，
`value` 是原理图器件 `Footprint` 字段的原文（原样，空串也算一条）。两侧都先用
`_collect_footprint_titles` 建同一张 `uuid → 标题` 表，再交给 `_resolve_declared_footprint`
回答「这个字段声明了什么」，输出 `boardwise.footprint-declared/1`，形状只有
`schema`/`footprint`/`libraryId`：`value` 先 trim；**只有命中表且该标题非空**才返回标题
加原始库 id；普通名称、空串、以及本归档没有的中 id 一律把 trim 后的原文回填
`footprint`、`libraryId` 留空串。是哪个分支**不单独出字段**——`(footprint, libraryId)`
这一对已经说清，多读一个字段就是 Rust 侧只能靠复制该投影才对得上的东西。
`review-math-sample` 的输入是 `schema`/`name`/`queries`，每个查询以稳定 `queryId`
调用 `required_width_mil` 或 `required_spacing_mil`；输出 `boardwise.review-math/1`
保留原顺序、原始 float 和一位小数 `displayMil`，超 1000 V 的间距为 `null`。只有宽度
raw `value` 允许绝对误差 `1e-9`，且两侧都必须是 JSON float；`displayMil`、间距、id、
顺序和其他字段仍精确比较。只有这个新 kind 的差分报告行附加 `kind`，旧 15 行不加字段。
两份 compile 结果是**彼此独立的合同**：module 文档用
`draw-compile-result-v1.schema.json` 的 `candidates`，page 文档用
`draw-page-compile-result-v1.schema.json` 的 `pages`，投影字段也各说各的名字
（`candidateCount` 对 `pageCount`），不得把一份改名成另一份。两种形状共有的
`command`/`ok`/`failureCount`/`previewNames` 由 Rust 侧同一个阅读器产出；page 投影
只数 `pages`，不伪造它从未声明的 `candidateCount`。

### 3.1 两侧命令（默认路径与参数形态）

两侧 `differential` 共用同一套可观察参数面：`--flag PATH` 与 `--flag=PATH` 等价，
三个参数重复时**后者生效**（与 Python `argparse` 一致），并且都有仓库默认值。

```bash
mkdir -p .tmp_540/c1

# 不写 --cases/--root：默认是“代码旁的仓库”，与当前 cwd 无关
.venv/Scripts/python.exe -m tools.differential --output .tmp_540/c1/python-differential.json
rust/target/debug/boardwise-cli.exe differential --output .tmp_540/c1/rust-differential.json

# 等号写法与重复参数（后者生效）
rust/target/debug/boardwise-cli.exe differential \
    --cases=contracts/differential/cases.json --root=. \
    --output .tmp_540/c1/rust-differential.json

.venv/Scripts/python.exe -m tools.differential_compare \
    .tmp_540/c1/python-differential.json .tmp_540/c1/rust-differential.json \
    --output .tmp_540/c1/comparison.json
```

默认值固定为仓库自身：Rust 用编译期 `CARGO_MANIFEST_DIR` 上溯得到的仓库根，对应
Python 的 `Path(__file__).resolve().parents[1]`。`--cases` 缺省是
`<repo>/contracts/differential/cases.json`，`--root` 缺省是 `<repo>`，两者互相独立：
只给 `--root DIR` 时仍读仓库 case book。**不得**把 cwd 当作默认值。

比较器移除 `runner` 字段；旧 kind 的其余 JSON 值（包括 case 顺序、actual/expected
与 ok）必须完全一致。621A 的 `review-math-sample` 另外只做上述具名宽度归一化，
并重新推导 case `ok`，不允许 runner 自报其值不支持的 verdict。报告同时给出双方规范化
SHA-256。`ok=true` 才表示对拍通过，不能把“两个进程都退出 0”当作内容一致。

### 3.2 退出码与错误边界

| 情形 | 退出码 | stdout | stderr |
| --- | --- | --- | --- |
| 全部 golden 一致 | 0 | differential 报告 | 空 |
| golden 不一致 | 1 | 报告（`ok=false`） | 空 |
| `-h` / `--help` | 0 | usage 文本 | 空 |
| usage error（未知 flag、缺值） | 2 | 空 | 纯 usage 文本，**不是** JSON envelope |
| runner 拒绝（schema 拒绝、I/O、未知 kind、`--output` 父目录不存在） | 2 | 空 | 一个 `boardwise.cli-result/1` envelope（`command: differential`、`error.code: BAD_REQUEST`） |

usage 文本不要求与 argparse 逐字相同（flag 语法是各自实现的），但两边都不许把
usage error 混成 domain envelope。`--output` 在打印报告**之前**写盘：写失败时 stdout
保持为空，不会出现“报告已打印但退出码是 2”。`--output` 文件用 LF（与 Python 的
`write_text_lf` 一致，便于按字节记录）。

### 3.3 输入 schema 校验与依赖

`boardwise-core/src/schema.rs` 是 `tools/contract_validate.py` 的 Rust 移植：
`project_case` 在每种 kind 投影前都会用 `contracts/json/<kind>.schema.json` 校验输入，
schema 文件按 Python 口径从“代码旁”的仓库读（不受 `--root` 影响）。语义要点：全树
预检（未知关键字、未知 `type`、`$ref` 链/环/悬空）、`$ref` 是 applicator、`items` 只
作用于 `prefixItems` 之后、`enum/const` 递归且 `true ≠ 1`、`1.0` 算 integer、非有限数
拒绝（`NaN` token 与 `1e999`）。

`contracts/json` 现有 **22 份 schema**：11 份对应上述 differential kind，另有
`bridge-error-v1`、621D2 的 declarations 两份、621D3 的 connectivity 两份、621D4 的
pcb-design 两份、621D5 的 stream 两份和 621D6 的 pcb-board 两份。11 份 differential schema
由 `schema.rs` 的单元测试整树预检，公开差分输入作为正例逐个跑；page 与 module 两份 compile
合同另有负例，证明任一输入都过不了对方的 schema、也进不了对方的 kind。621D2–D6 的十份不是
第 12 个 differential kind、不改 case book/manifest，分别由 `boardwise-core/tests/model.rs`、
`connectivity.rs`、`pcb_design.rs`、`pcb_design_stream.rs` 与 `pcb_board.rs` 用同一校验器验证正反例。
`epru-stream-sample-v1` 与 `review-math-sample-v1` 的输入都来自
`contracts/differential/sources/` 的匿名合成声明，不含真实工程。

`regex` 依赖**只**服务于 schema 的 `pattern` 关键字（`tests/test_540c_workspace.py`
钉住：它只能出现在 `schema.rs`，CLI 依赖里不许有）。Rust `regex` 没有反向引用/环视，
Python 合法而 Rust 拒的 pattern 会报 schema 错误——更严，不会放空闸。现有 pattern
全部落在 `regex` 实际支持的语法里：字符类（如 `[0-9a-f]`、排除分隔符的 `[^/\\]`）、
分组（含非捕获组 `(?:…)`）、交替 `|`、`{64}`/`*`/`+`/`?` 量词与 `^`/`$` 锚点；没有
反向引用，也没有环视。Python 的 `$` 在串尾换行前也会匹配，这一点由 `pattern_matches`
模拟，不靠改写 pattern。新增 pattern 前先确认它在两个引擎里同义——不要依赖一份会
过时的“现有 pattern 清单”。

### 3.4 语料对照（`--ignored`）

两批对照语料由 Python 侧生成，默认不跑：`cargo test` 里它们显示 **ignored**，
ignored 不是通过。需要显式带上语料变量并加 `--ignored`：

```bash
.venv/Scripts/python.exe .tmp_adversarial540/geometry-rust/gen_float_corpus.py
.venv/Scripts/python.exe .tmp_adversarial540/geometry-rust/gen_number_corpus.py
.venv/Scripts/python.exe .tmp_adversarial540/geometry-rust/gen_geometry_corpus.py
.venv/Scripts/python.exe .tmp_adversarial540/rust-schema/gen_schema_corpus.py

BOARDWISE_540C_FLOAT_CORPUS=.tmp_adversarial540/geometry-rust/float-corpus.jsonl \
BOARDWISE_540C_NUMBER_CORPUS=.tmp_adversarial540/geometry-rust/number-corpus.jsonl \
BOARDWISE_540C_GEOMETRY_CORPUS=.tmp_adversarial540/geometry-rust/geometry-corpus.jsonl \
BOARDWISE_540C_SCHEMA_CORPUS=.tmp_adversarial540/rust-schema/schema-corpus.jsonl \
bash .tmp_540/rust-buildtools/cargo-local.sh test -p boardwise-core \
    --test python_compat_corpus --test schema_parity -- --ignored
```

### 3.5 跨语言 CLI 检查

`tests/test_540c_cross_language.py` 起两个真实进程对比：成功（空格/等号写法、重复
参数、`--output` 文件与 LF）、`-h/--help`、usage error、schema 拒绝、未知 kind、
`--output` 父目录缺失，以及 golden 不一致的 0/1 语义。Rust 二进制未构建时该模块
**skip** —— skip 不是验收：交卷前必须先 `cargo build -p boardwise-cli` 再实跑，
并看到这组测试 passed。

需要有意重建公开 golden 时，先审查输入来源与 diff，再运行：

```bash
.venv/Scripts/python.exe -m tools.build_differential_fixtures
```

永久兼容闸位于 `tests/test_540c_contracts.py`、`tests/test_540c_differential.py`、
`tests/test_540c_schema_semantics.py`、`tests/test_540c_generator_validation.py`、
`tests/test_540c_process_contract.py`、`tests/test_540c_cross_language.py` 和
`tests/test_540c_workspace.py`，覆盖 CLI 漂移与跨语言进程边界、真实/合成 JSON 正例、
schema 负例、来源哈希、golden 失败路径与 workspace/文档边界。

### 3.5.1 `--golden`：拿案例书当唯一金标（621E6）

旧链是 **Python 报告 vs Rust 报告**：两侧各自对 case book 金标，再比较两份报告；
它仍要求 Python runner 在场。621E6 增加第二条链 **golden vs Rust**——直接把一个真实 Rust
`boardwise.differential-report/1` 对着 `contracts/differential/cases.json` 的
`expected` 复核，因此 Python 差分/IPC 实现被删除（R1）之后它仍然可导入、可运行：
`tools/differential_compare.py` 不 import `tools.differential`，也不 import 任何
`boardwise` 生产投影。新链不改生产行为，也不替代旧链。

```bash
# 旧链（两个位置参数）原样保留
.venv/Scripts/python.exe -m tools.differential_compare \
  .tmp_621e6/python-differential.json .tmp_621e6/rust-differential.json \
  --output .tmp_621e6/cross-language.json

# 新链：--golden 恰收一个 Rust 报告；--cases 缺省是仓库案例书
.venv/Scripts/python.exe -m tools.differential_compare \
  --golden .tmp_621e6/rust-differential.json \
  --cases contracts/differential/cases.json \
  --output .tmp_621e6/golden-comparison.json
```

复核语义（与旧链共用同一套归一化，故两条链的 Rust 规范化 SHA-256 必须相等，可对拍）：

1. case 数、逐行 `id`、`runner == "rust"`、report/row `ok` 是 JSON bool；
2. 每行 `expected` 的 canonical bytes 必须**等于案例书**的 `expected`——金标是案例书，
   报告自带另一份就拒绝，而不是判成 mismatch；
3. 只有 `review-math-sample` 行可以带 `kind`（且必须带），只有它能用 `math_case_ok`
   的 1e-9 宽度容差；其他 kind 带 `kind` 直接拒绝，`displayMil`、间距、id、顺序、
   schema 一律按 canonical bytes；
4. 每行 `ok` 必须是用 `actual` 对**案例书 expected** 重算出来的结果，report 顶层
   `ok` 必须是全部行重算结果的合取——不信 runner 自报；
5. 报告/案例书身份不符、缺字段、布尔类型错、自报 verdict 与实际不符，都算**无效输入**
   （golden 模式退出 2、stderr 一行 `error:`、不写 `--output`），不得伪装成一次正常
   mismatch；诚实的“值不一致”才是 mismatch（退出 1，`ok=false`）。
6. golden 模式的 `--output` 是 **create-new-only**（699A）：目标路径**已存在**就在加载任何输入
   **之前**退出 2，stderr 一行含 `choose a new path`、stdout 空，旧文件**不删、不改名、不覆盖**
   ——上一轮的 `ok=true` 文档若留在原处，唯一诚实做法是拒绝写，归档由用户自己做。写盘本身用
   独占 `x` 模式（`write_new_text_lf`），把“检查之后、open 之前”的竞态窗口也关上；旧的
   `write_text_lf` 与其调用方语义不变。
7. 两种模式的**最终写失败**（例如 `--output` 父目录不存在）统一 **退出 2**：stderr 一行
   `error: cannot write <path>: …`、stdout 空、**无 traceback**，且**不自动创建父目录**。
   “算出了结论但交付不了”既不是 match 也不是 mismatch，退出 1 加 traceback 会被读成后者，
   所以写盘在 print 之前、失败即返回。

旧链继续输出 `boardwise.differential-comparison/1`（字段不变），新链输出
`boardwise.golden-comparison/1`：`ok`、`caseCount`、`rustRunner`、
`rustNormalizedSha256` 与归一化说明，没有 Python 侧字段。两位置参数形式下传 `--cases`
是 usage error（退出 2），不静默忽略。聚焦闸：
`tests/test_621e6_golden_direct.py`，加上 §3.5 列的 540C 组与
`tests/test_621a_review_math_differential.py`。

## 3.6 `module-import`（038Q2）

第三个 CLI 子命令，也是 Rust 侧第一处**带业务输入结构**的纯转换：把固定上游
（固定上游提交 `69af00c0db3960757bff36a68edb286adcd64458`，溯源路径见 `contracts/module-import/`）的两种模块 JSON
归一化成既有的 `boardwise-circuit-spec` v1，并生成候选 catalog/manifest。

```bash
rust/target/debug/boardwise-cli.exe module-import --output blocklib/modules
# 显式输入：--curation <PATH>（默认 <repo>/contracts/module-import/curation.json）
#          --root <DIR>（默认仓库根，curation 里的相对路径相对它解析）
```

边界与纪律：

- **输入只能是脱敏派生物**（`contracts/module-import/`）。原始下载留在
  `.tmp_038q2_upstream/` 不入库；`source-manifest.json` 同时记原始 SHA、脱敏派生
  物 SHA、上游 LICENSE 与过滤口径，`curation.json` 逐条记端口的人工 direction/class
  裁定——端口缺裁定、或裁定的方向不在 `source/load/input/output/feedback` 里一律拒绝，
  `dir` 与端口名从不被猜成方向。curation 的 `sourceManifest` / `license` 指向这两份
  输入，run 会校验：ledger 与 curation 的 upstream repo/commit 一致、每个 asset 的
  `sourcePath`/`sourceSha256` 与 ledger 一致、脱敏源文件与 LICENSE 的字节哈希与
  ledger 记录一致，否则整批拒绝。
- 输出**只到目录**：`circuits/*.circuit.json`、`catalog.json`、`manifest.json`、
  `upstream/LICENSE`（curation 那份的逐字节副本）。先算完所有候选再预检写盘；同名
  同字节允许（可重跑），不同则拒绝，不覆盖、无 `--force`。manifest 记全部输入/输出
  SHA（含 `source-manifest.json`、`LICENSE` 与 `upstream/LICENSE`），自身不入哈希，
  不写时间戳。
- **路径边界**：curation 内的一切输入相对路径（`standardParts`/`sourceManifest`/
  `license`/`source`）必须是相对 root 的普通组件，绝对路径与 `..` 一律拒绝；`output`
  必须是非绝对的、仅 Normal 组件的相对路径。`write_outputs` 自己再查一遍，不依赖上层。
- 全部事实 `provenance: ai_asserted`、`draft: true`；catalog 默认
  `maturity: candidate`、`identityStatus: unverified`、`notForDrawCompile: true`。
  未绑定的模块**catalog 的器件 `symbolRef` 为空**、**CircuitSpec 用 `GENERIC-<role>`
  占位**（`symbolRef` 在 loader 里 `required=True`，空串直接拒绝）；占位不是已解析身份，
  device UUID 绝不进该字段。唯一例外是 038Q10 的 opt-in 绑定，见下一节。
  接口 `role` 同理不可空，写上游端口名。
- Block 的 `author`/`contributors` 作为结构化 `attribution` 写进 catalog；没有该字段的
  Role Topology 不编造。
- 通配脚（`U.VOUT*`、`J_USB.VBUS*`…）原样留在 members 并列入
  `unresolvedWildcards`，不猜脚号；本批不声称 compose、原生 CBB、PCB 或硬件验证，
  也不进入 draw compile。
- 退出码：0 写出候选；usage error（缺 `--output`、未知 flag）纯文本 2；输入/归一化
  拒绝是 `boardwise.cli-result/1` envelope（`command: module-import`）2。
- 测试：`rust/crates/boardwise-core/tests/module_import.rs`（真实四资产 + 合成拒绝用例，
  scratch 目录每次唯一、不删除）、`rust/crates/boardwise-cli/tests/module_import.rs`
  （进程面、LICENSE 字节一致）、`tests/test_038q2_upstream_module_seed.py`（用既有
  CircuitSpec loader 读回四个输出，核对端口映射、来源 allowlist、catalog/manifest
  哈希，并在原始样本存在时用运行期收集的 free text 反查泄漏——具体标识不写进仓库）。

### 3.x 038Q10：按模块 opt-in 的符号身份绑定

`contracts/module-import/curation.json` 顶层可声明：

```json
"symbolBook": {
  "index": "blocklib/symbols/index.json",
  "profiles": "blocklib/symbols/profiles.json",
  "defaultIdentity": "generic"
}
```

只有声明了 `"identityBinding": "book"` 的 asset 走绑定；缺省仍走 `GENERIC-<role>`
老路，逐字节不变。`defaultIdentity` 只接受 `generic`（全局默认永远是占位，绑定必须
逐个资产点名），`role_topology` 资产声明该值一律拒绝，其它取值也拒绝。

绑定开启后的硬约束（任一不满足整批 Err，输出目录不留半套文件）：

- 两个 book 文件都进 `manifest.inputs`，**永不进 outputs**（不复制到
  `blocklib/modules/`）；`index.profileBookSha256` 必须等于 `profiles.json` 的实算
  SHA-256，每条 `profileSha256` 按 Q8 的同一算法重算（插入键序、`indent=2`、尾换行；
  serde_json 默认 map 会排序键，所以**不重新渲染**，而是从 book 原文取该 profile 对象
  的字节、去掉作为数组元素的额外缩进再哈希）；
- `entry.maturity` 必须 `candidate`；每条 binding 的 `deviceUuid` 在该 entry 内唯一；
  绑定到的 device 必须**唯一命中一条 entry**（0 条 = 未绑定、≥2 条 = 重复绑定，都拒绝）；
- binding 的 `lcsc`/`mpn` 必须与模块声明的完全一致；
- 每个非通配 `role.pin` 必须以**脚号或脚名全等**命中该 role 对应 profile 的 pin——
  禁止前缀/模糊匹配；
- 启用的模块含任何 `*` 成员即拒绝（通配组无法对到具体脚），未启用模块保持原通配记录，
  不借机展开；
- 通过后：catalog 与 CircuitSpec 的每个 part 得到**同一个**真实 `symbolRef`，
  catalog `identityStatus` 变 `bound`（`maturity` 仍 `candidate`、
  `notForDrawCompile` 仍 `true`），limitations 改为真实 book 来源 + 「离线编译/
  编辑器/硬件验收未完成」，不再保留「没读 SymbolProfile」的旧句，也不写可投板/可互换。

本批只证明**身份绑定**：PresentationSpec、离线编译与几何校验不在其内，book 的完整
contract 仍是 `tools/check_symbol_book.py`（不另写一套几何算法），
测试见 `tests/test_038q10_symbol_binding.py` 与 `tests/test_038q8_symbol_book.py`。


### 3.y 038Q12：显式电气脚位合同（`pinGroups` / `portPins` / `nc`）

上游 block 的 `internal_nets` 里有一类成员写成 `<role>.<pin>*`（`J_USB.GND*`、
`D_ESD.I/O1*`、`U.VOUT*`）：它指的是**一组**物理脚，展开方式上游没写。038Q12 把这件事
变成受管、可审计的显式裁定，放在 `curation.json` 的 asset 上：

```json
"identityBinding": "book",
"pinGroups": { "J_USB.GND*": ["J_USB.A1B12", "J_USB.B1A12"] },
"portPins":  { "VBUS_5V": ["J_USB.A4B9", "J_USB.B4A9"] },
"nc":        ["U.7"]
```

- **只对绑定的 `block_template` 有效**。未绑定资产或 `role_topology` 上出现这三个字段
  一律拒绝：字段写了却没有任何 profile 可对，就是一条本批根本不生效的决定。
- `pinGroups` 是**逐组人工裁定，不是前缀展开**：key 必须逐字等于上游某个通配成员
  （缺映射、多映射都拒绝），value 非空、每项同 role、`*` 不得残留、每项精确解析到唯一
  物理脚。映射进来的成员替换原通配成员落到原网，其它成员原样保留。
- 解析规则（`resolve_pin`）：`role.pin` 以**脚号或脚名全等**命中 profile，必须**恰好一个**；
  0 个 = 不是该 profile 的脚（前缀/模糊一律不算），≥2 个 = 脚名被多脚复用（`USBLC6` 的
  `I/O1`、Type-C 的 `VBUS`），**必须改写脚号**，不许挑第一个。profile 内脚号必须唯一，
  复合脚号 `A1B12` 是**原子**，不许拆成 `A1`/`B12`。
- `portPins` 只对**非** `port_pin_only` 端口有效：上游 `ports.VBUS_5V.at = J_USB.VBUS`
  指向两个同名物理脚，`at` 本身无法唯一定位，所以由 `portPins` 点名；每个显式脚必须是
  该端口网（`port.<name>`）的成员，且必须被 `at` 的脚名/脚号覆盖（`J_USB.VBUS` 不能
  变成第三个脚）。`port_pin_only` 端口声明该字段拒绝——它的网就是那一根脚，没有第二
  个成员可点。
- `nc` 只收**显式 no-connect**（符号自己标 `NC.` 的脚）。NC 必须解析到唯一脚、不得重复，
  且不得落在任何网上（含 `port_pin_only` 网）。**没声明连接的脚不叫 NC**：它们进 catalog
  `unstatedPins`（用 `role.脚号`），既不能伪造成 NC，也不能塞进 net。
- 绑定模块按 profile **逐脚对账**：connected（写进 circuit 的成员，按解析后的
  `(role, 脚号)` 统计，脚号/脚名两种写法跨网即冲突）、nc、unstated 三类**互斥且覆盖**
  全部物理脚。未绑定模块读数不变（`unstatedPins: []`、`unresolvedWildcards` 原样）。
- 生成的 limitations 必须写明：显式脚位映射**不代表内部短接**，也不是 datasheet 读数、
  离线编译、编辑器回读或硬件验收。

这一批只把**身份与电气脚位**变成可机检的：CH340C 的七个 part 绑定书里的真实
`symbolRef`、五组通配消失、`U.7` 是唯一 NC；`maturity` 仍 `candidate`、
`notForDrawCompile` 仍 `true`、CircuitSpec `draft` 仍 `true`。测试见
`rust/crates/boardwise-core/tests/module_import.rs`（负例为主）与
`tests/test_038q12_ch340c_electrical_contract.py`（发布物为主）。


## 4. 迁移与派单纪律

迁移顺序固定为 **纯函数/几何 → parser/model → review → draw → daemon 最后**。
0.6.x 新工具/引擎默认 Rust，例外必须登记；旧工具按「合同对齐 → Rust 默认 →
临时 Python fallback → 删除旧实现」垂直迁移。Python fallback 只过渡，不形成长期
双业务实现；0.7.0 验收受支持主流程，不要求逐行翻译全部 Python，connector/DSH
薄适配可留 TypeScript。

跨语言合同、shared parser/model/core/CLI 或进程边界变化，走
`tasks/shared-platform.md` 的集成锁；审查与绘制算法分别由 `tasks/review-line.md`、
`tasks/draw-line.md` 派单。迁移与算法变化不得同批，shared、全量测试与真机串行。
路线与版本边界见 `docs/roadmap.md` §10；540C 验收记录见
`tasks/540c_rust_platform.md`。本文件不授权全局安装、真实工程写、Git 写或发布。

## 5. 审查线迁移入口（621）

审查线的当前计划见 [`tasks/621_review_rust_migration.md`](../tasks/621_review_rust_migration.md)。
621A/B/C、621D1 的 shared 几何、621D2 的 declarations、621D3 的 connectivity 和 621D4 的
原始 PCB 库+design 合批均已完成工作树聚焦验收；621D5 的原文流评估和 621D6 的单板合批均已完成；621D5 生产不采用 stream；过滤后
stream 仍慢于 canonical。621D7 的 VoltageSpacing 整规则垂切（rule 域）已完成，见 §13。前序记录见
[`tasks/621a_ipc_math_differential.md`](../tasks/621a_ipc_math_differential.md) §9、
[`tasks/621b_track_ampacity_rust.md`](../tasks/621b_track_ampacity_rust.md) §9、
[`tasks/621c_voltage_spacing_rust.md`](../tasks/621c_voltage_spacing_rust.md) §7、
[`tasks/621d_geometry_rust.md`](../tasks/621d_geometry_rust.md) §10、
[`tasks/621d2_canonical_model.md`](../tasks/621d2_canonical_model.md) §8、
[`tasks/621d3_design_connectivity.md`](../tasks/621d3_design_connectivity.md) §8、
[`tasks/621d4_pcb_design_library.md`](../tasks/621d4_pcb_design_library.md) §9 和
[`tasks/621d5_stream_design.md`](../tasks/621d5_stream_design.md) §9。
621D7 整规则垂切已完成（§13）。生产调用必须按批执行，禁止逐函数、
逐记录、逐网对启动 Rust 进程；默认仍是 `off`，`auto` 尚未开放，exe/pip 尚未携带 Rust。

## 6. `review-math` 生产批入口（621B/C）

```bash
rust/target/debug/boardwise-cli.exe review-math < batch.json > projection.json
```

子命令只从 stdin 读取 `boardwise.review-math-sample/1`，向 stdout 写
`boardwise.review-math/1`；**不读仓库 schema、case book 或工程文件**。成功 exit 0、stderr
为空；输入/语义错误为 exit 2 + `boardwise.cli-result/1`；多余参数是 usage exit 2。
core 和 CLI 同时限制 4096 queries / 4 MiB，Python 适配器另执行 30 s 超时，超限不截断。

Python 侧由 `boardwise.rules.reviewmath` 统一发现二进制并校验响应身份、数量、有限 JSON float
和 `displayMil`。`BOARDWISE_RUST_REVIEW` 当前只有两态：

- 缺省 / `off`：原 Python 路径；TrackAmpacity 仍逐层调用 `required_width_mil`，VoltageSpacing
  仍逐网对调用 `required_spacing_mil`，不需要二进制；
- `require`：每个规则的 `check` 至多一个 Rust 进程。TrackAmpacity 按唯一 `(amps, inner)` 去重；
  VoltageSpacing 按 priced 电压的 `abs(v)` 与 `abs(a-b)` 构造可能 judged 超集。空批零进程，
  后端错误均不回退 Python，既有 `rules_errored` 具名记录该规则。
- spacing 数值仍须有限 JSON float 和一位 display；超 1000 V 时允许 value/display 同 null。
  `auto` 和其他值具名拒绝，不猜测、不静默降级。

二进制可用 `BOARDWISE_RUST_BIN` 显式指定；源码开发缺省发现 `rust/target/debug/boardwise-cli[.exe]`。
当前 exe/pip 未携带 Rust，缺少显式路径时 `require` 会具名失败，不宣称默认可用。
完整 Finding 对拍和性能读数见 `tasks/621b_track_ampacity_rust.md` §9 与
`tasks/621c_voltage_spacing_rust.md` §7。

## 7. `geometry` 生产批入口（621D1）

```bash
rust/target/debug/boardwise-cli.exe geometry < shapes-and-queries.json > result.json
```

`geometry` 与 `review-math` 共用 shared 的 mode/binary/timeout/JSON 进程底座，不读仓库 schema。
输入 `boardwise.review-geometry/1` 的 shapes 只声明 `radius/layers/component/isPour/rings`；
Rust 从 rings 重建 bbox、witness、排序边与 solid containment，不采信调用方预计算值。
输出 clearances 为 `{queryId,a,b,distance}`（不可测三项全 null），connectivities 为
`{queryId,touching:[[i,j],…]}`。上限为 4096 输出查询、64 MiB 输入、16M 内部候选对和
60 s 适配器超时，超限不截断、不回退 Python。

`core.measuremath` 负责索引/类型/另一端数组为空校验和 ClearanceResult 身份重建。
`off` 保持 Python `_best_pair` 与 `_touching`；`require` 时：

- `VoltageSpacing.check` 将所有净对的 sameLayerOnly × ignoreWithinComponent 四变体合并为
  一个 geometry 进程；pitch 的 ignore=true 外查已包含，不另起进程。
- `pour_connectivity` 每次调用一批 touching pairs，Python 继续 union-find、area 和 island 组装。
- ROBOT 的 3 净对为 12 个输出查询、172476 个内部候选对；完整验收和性能读数见
  `tasks/621d_geometry_rust.md` §10。


## 8. `model` declarations 批入口（621D2）

```bash
rust/target/debug/boardwise-cli.exe model < canonical-input.json > canonical-model.json
```

`model` 与 `review-math` / `geometry` 共用 shared 的 mode/binary/timeout/JSON 进程底座，不读
仓库 schema、case book 或工程文件。输入是 `boardwise.canonical-model-input/1`，按 domain 分派；
本节为 `pcb-declarations`：每条 record 的 `body` 必填且为 object，key 已由 Python 的
`parse_id_tuple` 归一化。输出 `boardwise.canonical-model/1` 按 queryId 原序回接并逐字段回显
identity，包含 LayerInfo/StackupEntry/NetMeta 三个声明表。

- 上限为 4096 documents、262144 条 declaration records、64 MiB 输入和 60 s Python 超时；
  空 documents 零进程，有 document 但 records 为空仍返回三个空集合。超限、错 identity、
  非有限数、错类型或坏响应均具名拒绝，不截断、不回退 Python。
- `off` 保持 `parsers/epru.py` 原声明分支且零 Rust 进程；`require` 每个
  `collect_pcb_context` 至多一个 model 进程，随后原 Python 几何解析继续。容器、行框、
  ticket/client 一致性视图和 `parse_id_tuple` 没有迁移。
- 两个真实消费者是 `core.highspeed.identify_diff_pairs` 与 `core.measure.read_stackup`；
  ROBOT 和第二公开板的完整 BoardGeometry off/require 相等，合成 eprj3 单/双板身份不串。
- 两份 schema 为 `canonical-model-input-v1.schema.json` 与 `pcb-declarations-v1.schema.json`，
  不新增 differential kind、不改旧 17 case。验收和性能见
  [`tasks/621d2_canonical_model.md`](../tasks/621d2_canonical_model.md) §8；该小域当前有进程成本，
  默认不切换，也不据此宣称完整 DesignModel/parser 已迁移。


## 9. `model` connectivity 批入口（621D3）

`domain="pcb-connectivity"` 复用同一个 `boardwise-cli model` 命令、输入上限和进程底座。
Python 仍读取 PcbContext 与 DEVICE/FOOTPRINT/SYMBOL 库表；Rust 将 placements、pads、padNets
和库表组装成完整 DesignModel，输出 `components/nets/raw` 以及本 PCB 单文档读取的五个空
provenance 字段和 `pinWires: null`。

- 输入/输出合同分别是 `pcb-connectivity-input-v1.schema.json` 与
  `pcb-connectivity-v1.schema.json`。props、值和封装回退、Symbol 名字、先 pads 后 padNets、
  重复 pin 只补 null 网、位号首次位置最后组件、自然脚序和反向构网均有差分钉。
- `off` 保持 `parsers/epro2_model.py` 原组装且零进程；`require` 每个 PCB document 一个
  connectivity 批。无 PCB document 保持 empty model，零进程；多板仍由既有 runner 逐板调用，
  重复 PCB 和分歧库继续在 eprj3 adapter 拒绝。
- 两个真实消费者是 `engines.review.run_review` 与 `core.architecture.generate_architecture`；
  ROBOT、LLC 和第二公开板的完整 model、Finding、architecture 均 off/require 一致。
- 非 ASCII numeric（含 `²`）与容器属性值在 require 下保守具名拒绝，off 原行为不变。
  不能把这类边界写成全输入等价，也不能把 Python 库表输入说成 Rust 已迁移原始库 parser。

验收与性能见 [`tasks/621d3_design_connectivity.md`](../tasks/621d3_design_connectivity.md) §8。
ROBOT 的 build_design_model 包含 declarations 与 connectivity 两次进程，median 从 off
0.0283360s 到 require 0.0904269s，默认不切换。下一批 621D4 迁移原始库表并评估合批。


## 10. `model` 原始库+design 合批（621D4）

`domain="pcb-design"` 将 PcbContext 与原始 DEVICE/FOOTPRINT/SYMBOL documents 一次输入，
同一进程返回 `library` 和由该 library 组装的完整 `design`。这是生产 `build_design_model`
当前使用的 domain；621D3 的 `pcb-connectivity` 仍保留给已归一化库表的直接调用，两个 domain
不互相改名，也不把 D3 的库表说成 Rust 已读原始文档。

- 输入/输出合同为 `pcb-design-input-v1.schema.json` 与 `pcb-design-v1.schema.json`。
  PCB 侧 DEVICE/FOOTPRINT 是 last-META/last-document wins，title 不 trim；SYMBOL 双 pin 键、
  parentId 命中后已写不回退、字段 first-writer、空 table 不清旧值。它们与 038L/M/N 的
  first-wins 投影是不同读法，旧 differential 不改。
- `off` 的三个公共库 API 与 build_design_model 都保持 Python 原路且零进程；`require`
  每 build 为 declarations + pcb-design 两批。公共库 API 也复用该批并只取 library，
  不另起 library+connectivity 第三进程。无 PCB 的 build 仍为空 model 且零进程。
- `core/libraryjson.py` 严格校验 library，再通过 `designjson.decode_result` 校验 design；
  不允许第二套 design 校验器。uuid=None 与 SYMBOL 空串按旧规则跳过，不能在 Python 预检误拒。
- ROBOT、LLC 和第二公开板的 library/model/run_review/generate_architecture 均 off/require
  一致，合成 eprj3 单/双板和同内容库副本通过；重复 PCB/分歧库仍由 038P1 拒绝。

验收与性能见 [`tasks/621d4_pcb_design_library.md`](../tasks/621d4_pcb_design_library.md) §9。
ROBOT 为 5997 work items、1,573,478 bytes，median 从 off 0.0261516s 到 require 0.2669219s。
合批减少进程数，但逐记录 JSON 传输成为主成本，默认不切换；621D5 针对该输入成本优化并复用
Rust EPRU 行框，不宣称容器 parser 已完成。


## 11. `model` 原文流实验与 canonical 裁决（621D5）

`domain="pcb-design-stream"` 是显式差分/实验 API，不是生产默认路径。Python 将一致性视图已经
存活的 EPRU 记录原行切片，Rust 复用既有行框和 D4 normalized 合装入口，输出与 D4 相同的
library+design。DOCHEAD、空 body、malformed 记录和非 string id 都具名拒绝；Rust 不重做
ticket/client 一致性裁决。

`Epro2Source.raw_chunks/raw_origins` 不参与 repr/eq：`.epro2` 一个 chunk，`.eprj3` 每个
`.epcb2` 一个 chunk，record.line_no 只在自己的 chunk 内寻址。库集合与 D4 相同，不按目标板
chunk 过滤；任一 document 缺原文时，生产回退 canonical，不能半流半 canonical。

性能裁决：

- 原始 D4（5997 work items）require 0.2669219s；未过滤原文流 0.6025164s；
- 共享语义过滤后（2066 work items）原文流仍 0.5274181s，canonical 0.1668495s。
  因此生产 `_one_batch` 固定 `pcb-design`，只有显式 `libraryjson.build_stream` 使用实验域；
- 过滤只传 DEVICE/FOOTPRINT META 和 SYMBOL PIN/ATTR，库/model/Finding/architecture 不变。
  canonical request 从 1,573,478 降到 643016 bytes，off median 0.0320180s。

验收见 [`tasks/621d5_stream_design.md`](../tasks/621d5_stream_design.md) §9。该实验不证明
优化成功，也不构成 auto/默认切换。621D7 整规则垂切已完成（§13）。


## 12. `model` declarations+design 单板合批（621D6）

`domain="pcb-board"` 将 D2 declaration records 与 D4 designInput 一次输入，返回
`declarations + library + design`。D2 `declarations_of`、D4 `normalized/document_header` 和
D2/D4 单结果 decoders 都是同一实现，未新增第三套模型。

- `defer_declarations=True` 仅延迟 LAYER/LAYER_PHYS/NET 三表，其他几何和 stats 不重复；
  build 在返回前回填同一 PcbContext，pads 的 effective_layer_ids 只补读一次。
  off 禁止 deferred，且 require 失败后 off 会具名拒绝，不读半成品或误起 Rust。
- 新鲜 `build_design_model` 从 declarations + pcb-design 两进程降为 **一个 pcb-board 进程**；
  后续 `build_board_geometry` 复用回填后的 context，不再起 declarations 批。
  公共库 API 也走 pcb-board 并只取 library，无 PCB 时 declarations 为空而库不丢。
- D2 declarations、D3 connectivity、D4 canonical 与 D5 explicit stream 的直接 API 保留；
  D6 是新增 domain，不是旧合同改名。
- ROBOT、LLC 和第二公开板的 declarations+library+model+BoardGeometry+两个审查消费者全部
  off/require 一致；合成 eprj3 单板/双板逐板一批。

ROBOT 为 2187 work items、667213 bytes；build+geometry median 从 D5 的 require 0.1668495s
降至 **0.1493572s**，off 为 0.0303347s。验收见
[`tasks/621d6_pcb_board.md`](../tasks/621d6_pcb_board.md) §8。默认仍 off。

## 13. `rule` 整规则域（621D7）

`rule` 子命令吃 `boardwise.review-rule/1` 文档（`schema/name/shapes/clearances/nets/pairs`），
一个 name 一期只支持 `pcb-voltage-spacing`。`shapes`/`clearances` 逐字复用 geometry 的
记录词汇与解码器（已提 `pub(crate)`）；`nets` 带 `isGround`（Python 预判，Rust 不做网名
谓词）；`pairs` 显式给出四变体 clearance queryId。判定（同电位双豁免 → 不可测 →
band_unknown → 余量 → shortfall 的 pitch/severity 映射）在 Rust 一次完成，几何只经
`geometry::best_pair`、判据只经 `review_math::required_spacing_mil`；Finding 文案、UNKNOWN
行、priced 电压、排序、报告与退出码全留 Python，off/require 汇入同一段渲染代码。

- 行只携带该判定用过的数：`judgedVolts` 仅 band_unknown/pass/shortfall 非 null，
  `requiredMil` 仅 pass/shortfall 非 null（主代理裁定，rulejson 按此校验）。
- 上限复用 geometry 常量（64 MiB / 4096 clearances / 4096 pairs / 16M 内部候选对），
  Python 侧 command=`rule`、60 s；`len(names) ≤ 1` 不起进程，off 恒零进程。
- `_spacing_batch`/`_clearance_batch` 已退役；required-spacing 通道与 geometry 域保留为
  differential 与 pour_connectivity 的真实消费面。
- ROBOT off=require=冻结 SHA `38256374…9069d`，整规则 1 进程 655,792 bytes；11 合成形状
  真二进制 11/11。median off 1.4299095s → require **0.8114915s**。

验收见 [`tasks/621d7_voltage_spacing_rule.md`](../tasks/621d7_voltage_spacing_rule.md) §7。
默认仍 off；下一步评估 §4 剩余候选（livepath/unproven/triage/report）排产。

## 14. 分发、版本握手与 auto（621E1/E2）

- **发现顺序**：`BOARDWISE_RUST_BIN` 显式 → frozen `_MEIPASS/resources/rust/` → pip
  `boardwise/_rust/`（package-data，gitignored 构建产物）→ 源码 `rust/target/debug/`。
  第一个存在的候选即答案；**不版本购物**——命中候选版本不符具名拒，不跳下一个。
- **握手**：`boardwise-cli version` 报 `boardwise.cli-version/1` 与 workspace 版本；
  `resolve_binary` 命中后校验 `version == boardwise.__version__`，异版/非 JSON/超时/
  非零全部具名拒；`(path, mtime, size)` 记忆化，off 零握手。三处版本钉
  （rust workspace == pyproject == `__version__`）机器执行。
- **打包**：`build_exe.py` 在 PyInstaller 前 `cargo build --release -p boardwise-cli`
  并做版本交叉核对；pip 经 `[tool.setuptools.package-data]` 携带 `_rust/boardwise-cli*`。
  exe/pip 同件实测 off==require 逐字节一致（ROBOT）。
- **auto**：`MODES=("off","auto","require")`，**默认已是 auto（621E5）**：unset/空串即
  优先 Rust、具名失败回退 Python；`off` 保留显式调试/回滚。`rust_or_python` 原子整块回退，
  只吞 `ReviewMathBackendError`；诊断仅 `BOARDWISE_RUST_DEBUG=1` 一行 stderr；回退
  `rules_errored==[]`。D6 deferred 的 auto 回退 = 丢弃半成品 + `restore_stats()` +
  从零完整 Python build；off 仍抛 `DeferredDeclarationsError`。
  ROBOT `review --view pcb` default==off==require 逐字节一致，无二进制默认==off 零污染。
  集成全量 13844 passed/19 failed，默认切换零后端敏感新红（验收见
  [`tasks/621e5_default_auto.md`](../tasks/621e5_default_auto.md) §5）。
- **注意**：ROBOT `review`（schematic 默认视图）不触发 Rust 切片，模式对拍必须
  `--view pcb`。

验收见 [`tasks/621e1_rust_distribution.md`](../tasks/621e1_rust_distribution.md) §7 与
[`tasks/621e2_auto_mode.md`](../tasks/621e2_auto_mode.md) §6。退役方案见
[`tasks/621e_retirement_plan.md`](../tasks/621e_retirement_plan.md)（未执行删除）。
