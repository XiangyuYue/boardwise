# INTEGRATOR-NOTE（交主代理 / 唯一 Integrator 的越界处理项与边界说明）

Worker 严格只在 `.boardwise-task.json` `allowed` 内改动与提交。以下事项位于白名单之外，Worker **未改**；逐项给出精确位置、实测读数与建议处理。

## 1. `dataclasses.asdict(model)` 冻结锚哈希（越界既有测试，19 个失败 nodeid 共享 6 个常量字符串）

### 1.1 机制与独立推导
- `DesignModel` 新增字段 `placement_pin_view`（默认 `{}`）后，`dataclasses.asdict(model)` 顶层多出 `"placement_pin_view"` 键（这些 621 系列测试走的是 `parsers/epro2_model.py::build_design_model`（PCB 视图），其 `placement_pin_view` 值为 `{}`——本批未改 `epro2_model.py`）。
- 这些测试的 `model_hash` / `_digest(asdict(model))` 对**整个 `asdict`** 求 JSON SHA-256（见 `tests/test_621d3_design_connectivity.py:103-116`、`test_621d4_pcb_design_library.py:738` 等）。
- **关键基线事实（在补齐 `blocklib/` 与 `contracts/` 镜像的 `base_sha` `d6842f3` 纯净代码副本上实测）**：`base_sha` 下这三个模型的 `asdict` 哈希**本来就不等于**当前硬编码锚（它们停留在更早字段之前的钉，本批之前即已红）：

| 锚名 | 硬编码旧钉（`base_sha` 已红） | `base_sha`（无本批字段）实测 `asdict` 哈希 | 本批后实测 `asdict` 哈希（本批 `placement_pin_view={}`） | 去掉新键后的本批哈希 |
|---|---|---|---|---|
| `ROBOT` | `be8e59fde708643bd85af1d692fb408aa00f2ce2637fafe9b07a8b879372bdf4` | `6ec72fa8f2c1321c5ad7d6b5393868ff14bbcd52e39ffceba2b0e563db73c584` | `ac3b782e4d1c0031f961004214bec1f0276805def170992bd176e198c7176ec1` | `6ec72fa8f2c1321c5ad7d6b5393868ff14bbcd52e39ffceba2b0e563db73c584`（精确等于左二列） |
| `LLC` | `915d6a168f52919d98ecb2bbb4a179e1d275f9c7b2c34adfca61ee549918898e` | `ea28b524bf266e39060f93a391e6a2285762735139e15851ff041e87813fcf30` | `c815b2a4a4ec7cd7aded5b3dd7dc793501ad67677bfadc984d938ff41ea9dd80` | `ea28b524bf266e39060f93a391e6a2285762735139e15851ff041e87813fcf30`（精确等于左二列） |
| `SECOND` | `ba1f81d41d87e079b3aeedcf6ea90d85789db1020d079b2ac3dbc5b5e94935f9` | `feed7d12a1acd41e67ad5b2823f53f38c55f764f8f3c49dd49e340547c166847` | `2f885f3f2bb3201abed20d90e61ee635038068989caf68388ce967ab37d11890` | `feed7d12a1acd41e67ad5b2823f53f38c55f764f8f3c49dd49e340547c166847`（精确等于左二列） |

- 独立证明已跑通：`asdict` 递归剥除 `placement_pin_view` 后与 pristine `asdict` **完全相等（`True`）**，无任何其它字段值移动；从本批输出剥掉顶层 `placement_pin_view` 后算出的 SHA-256 精确回到 `6ec72fa8…` / `ea28b524…` / `feed7d12…`。

### 1.2 常量定义位置（只需改 2 个文件里的 6 个字符串即可覆盖全部引用）
- `tests/test_621d4_pcb_design_library.py` 的 `MODEL_ANCHORS`（第 120–139 行区间）的 `"model"` 三个值（当前在第 122、129、136 行）：分别把 `ROBOT`/`LLC`/`SECOND` 的 `"model"` 改为上表右二列（若 Integrator 裁定要连 `base_sha` 既有陈旧漂移一并同步到当前真实输出）。`test_621d6_pcb_board.py` 与 `test_621e2_auto_model.py` 均 `from test_621d4_pcb_design_library import MODEL_ANCHORS`，无需分别改值。
- `tests/test_621d3_design_connectivity.py` 的 `ROBOT_ANCHOR` / `LLC_ANCHOR` / `SECOND_ANCHOR`（第 79、86、93 行 `"model"`，汇总于第 99 行 `ANCHORS`）改为上表右二列；`model_hash` 调用点（含 565、1005、1011、1132 行）全部引用这些字典键。
- 当前失败 nodeid 全集（用主仓二进制 `BOARDWISE_RUST_BIN=E:\boardwise\rust\target\release\boardwise-cli.exe` 实跑 9 个 621 文件得到 `20 failed, 312 passed, 21 skipped in 21.73s`，其中 19 个是上述 model 哈希断言首红，第 20 个见 §1.4）：
  - `tests/test_621d3_design_connectivity.py`：`test_off_starts_no_process_and_keeps_its_hash`、`test_require_asks_once_per_document_after_the_declarations_batch`、`test_require_reproduces_the_full_model_of_every_anchor[LLC]`、`...[ROBOT]`、`...[SECOND]`（共 5）。
  - `tests/test_621d4_pcb_design_library.py`：`test_off_build_keeps_the_model_and_starts_no_process`、`test_require_asks_one_pcb_board_batch`、`test_require_reproduces_the_library_and_the_model_of_every_anchor[LLC]`、`...[ROBOT]`、`...[SECOND]`（共 5）。
  - `tests/test_621d6_pcb_board.py`：`test_a_fresh_build_asks_one_pcb_board_batch`、`test_require_fills_the_same_context_and_keeps_the_geometry[LLC]`、`...[ROBOT]`、`...[SECOND]`（共 4）。
  - `tests/test_621e2_auto_model.py`：`test_auto_success_is_require_byte_for_byte`、`test_a_binary_that_never_runs_starts_no_process_at_all[no-binary]`、`...[wrong-version]`、`test_the_fallback_is_a_python_build_and_asks_nothing_further`、`test_a_document_scoped_fallback_undoes_the_discarded_walk`（共 5）。
- 注意：这 19 个测试在 pytest 中**首个失败断言**就是 model 哈希行，哈希行之后的 `off` vs `require` 对拍断言被提前截断未执行；更新上述 6 个常量后建议 Integrator 在主仓用有效 Rust 二进制把这 4 个文件（加 `test_621d7`）重跑一遍确认后续断言（`asdict(required)` vs `asdict(off_model)` 两边同为 `{}` ppv 因此彼此相等）。

### 1.3 为何本 worktree 跑 621 默认缺二进制/有 skip
- 新 worktree 下 `core_reviewmath.binary_candidates` 默认找不到 `boardwise-cli.exe`，导致 `621d3`/`621d6` 出现 68 个 `ReviewMathBackendError ... no binary is there` 环境失败（本批未触碰 `reviewmath`/`epro2_model`/`boardjson`）。设置 `BOARDWISE_RUST_BIN` 指向主仓已编译二进制后 59 个恢复通过。主仓 `E:\boardwise` 下默认可找到二进制，Integrator 在主仓跑 L2 无需额外设置。

### 1.4 已证「零移动、纯既有基线红」的邻域红（1 个 nodeid，非本批造成）
- `tests/test_621d7_voltage_spacing_rule.py::test_the_robot_fixture_is_byte_identical_in_both_modes`：`ROBOT_SHA256` 钉 `55ef17c4519c1a761f24d63f5d06d2debb86b105b9d1989d641b61cbf4d2a71c`；在 pristine `base_sha`（带 `blocklib` 镜像）和本批代码下实测哈希**完全相同**，均为 `3d47baad4aa9784805bc0611604db8fce7599f967427a071e269df6fc44fc1bc`（该 payload 只含 findings/section/voltages/conflicts，不含 `asdict(model)`）。Worker 未改它，归属既有基线红交 Integrator 知悉。

## 2. `engines/checkup.py` 渲染函数未改（不在白名单）及当前已覆盖的 Markdown 面
- `engines/checkup.py` 的 `board_report_section`、`render_board_report`、`render_report_markdown` 均**未修改**（不在 `allowed`）。
- 已落地并实测覆盖的 Markdown：CLI 写出的 `board-report.md`（`_write_board_report`）与 `report.md`（`_write_checkup_markdown`）——两者在 `board_report.placementPinView` 非空时追加完整小节（含逐网名 kept/dropped 实例脚表与规定文案），无该键时与 `checkup.render_board_report`/`render_report_markdown` 输出**逐字节相等**。
- 持久化 `report.json` 的 `board_report` 派生统一走 `cli.py` 的 `_derive_checkup_report_sections` / `_write_checkup_report`，均已挂载 `placementPinView`（re-gate 路径从磁盘深拷贝保留）。
- 若 Integrator 希望**直接调用** `checkup.render_board_report(report)` / `render_report_markdown(report)`（绕过 `cli.py` writer）或 `board_report_section(report)` 时也自带本节，可在 Integrator 权限下做最小追加（在 `board_report_section` 返回前从 `report["board_report"]` 或调用方传入的 summary 挂载，并在 `render_board_report`/`render_report_markdown` 末尾追加 `render_placement_pin_view_markdown(section.get("placementPinView"))`）。本批不越界改它，也不声称已覆盖该直接函数调用面。

## 3. schema / differential / CLI 合同
- `contracts/json/review-report-v1.schema.json` 未改：`board_report` 为开放 object（无 `additionalProperties: false`），真实 `report.json` 带 `board_report.placementPinView` 经 `tools.contract_validate.validate` 实测 `[]` 通过，`test_540c_schema_semantics.py`、`test_540c_contracts.py` 全绿。Integrator 可决定是否补 schema 定义（非必需）。
- `contracts/cli/v1.json` 未改：无新参数/子命令/退出码/位置顺序，`dsh-plugin` 无新工具面，无需跟改。

## 4. `test_540c_differential.py` 在本 worktree 被预检 CRLF 拦截（主仓预检通过）
- Worker 选中 `tests/test_540c_differential.py` 跑 `run-tests` 时，pytest 启动前 `release_preflight` 报 3 个文件 SHA-256 不符（`未启动测试`）：
- `tests/fixtures/drawapply/divider.circuit.json`：manifest 期望（= 主仓字节）SHA-256 `dd1cc2ef269b316c792cf72a529666db883c1a1b7d7ee40a56d03ff963e84eb3`；worktree CRLF 字节 SHA-256 `b9c18eddb0cd725a1210864aef918194accd462364f970805a4d187823463b0d`（文件内容未改、仅换行符差异，`git status` 干净）。
- `tests/fixtures/drawapply/divider.presentation.json`：manifest 期望（= 主仓字节）SHA-256 `39d0c390a9e8753c904dfface5cee90d479df59eb6d7ee87014584655ed0d54e`；worktree CRLF 字节 SHA-256 `8e24caa1f73fabcc823ee80a05659e1165ebe49c08be3ca9071a8abe091b0b22`（文件内容未改、仅换行符差异，`git status` 干净）。
- `tests/fixtures/drawapply/library.json`：manifest 期望（= 主仓字节）SHA-256 `a4ec679d85c7b40685c9d34dbcf7bc8e3ddc760a4ad441de3b7c1e18c5c9cadc`；worktree CRLF 字节 SHA-256 `3e71fe8d6e339ea69e3d342897dbce72d93330ad505d86700563086d3c4afc94`（文件内容未改、仅换行符差异，`git status` 干净）。
- 只读调用 `release_preflight.check(Path("E:/boardwise"), full=False, components=set(), targets=["tests/test_540c_differential.py"])` 在主仓返回 **`[]`**（主仓文件为 LF 原字节）；本 worktree 因 `core.autocrlf=true` 且 `.gitattributes` 未给这些 fixture 设 `eol=lf`，checkout 成了 CRLF（`git status` 对这些 fixture 干净、字节零改动，Worker 全程未碰 fixtures）。
- 因此 Worker 未跑成 `test_540c_differential.py`（也未用直调 pytest 绕过 `run-tests`），但已在 `IMPACT.json` `l2_python_targets` 中保留它，供 Integrator 在主仓 L2 正常执行（含 `test_540c_differential` 的 review-report schema/differential 覆盖）。
