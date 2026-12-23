# R3 `placement_pin_view` 影响面分析（shared parser/model/report）

> 状态：骨架先于代码改动落盘，交付前已补全全部实测读数与越界红清单（详见 §4 与同目录 `REPORT.md` / `INTEGRATOR-NOTE.md`）。

## 1. 代码改动面（严格在白名单内）

- `src/boardwise/core/model.py`：仅给 `DesignModel` 末尾追加 `placement_pin_view: dict[str, list[dict[str, Any]]] = field(default_factory=dict)`（带注释说明），不改任何既有字段/方法/常量。
- `src/boardwise/parsers/schematic.py`：仅在 `_fill_board_model` 末尾（`duplicate_placement_flags` 赋值之后、107 `unproven` 循环之前）读取既有局部变量 `placed`、`kept`、`labels`、`uf`、`nc_set`、`merged_units`、`model.duplicate_designators`、`model.cross_page_designators`，构建并赋值 `model.placement_pin_view`。不往 `nets`/`net.pins`/`components`/`unproven_*` 写任何东西，不新增 union-find 边或改 `NETn` 命名。
- `src/boardwise/engines/review.py`：仅新增常量与纯函数 `placement_pin_view_summary`、`render_placement_pin_view_markdown`；不改 `BUILTIN_RULES`、`_rules_for`、`run_review`、`render_json`、`render_markdown` 或任何既有函数。
- `src/boardwise/cli.py`：仅在 `_derive_checkup_report_sections`、`_write_checkup_report` 增加 keyword-only 可选参数 `placement_pin_view=None` 并挂载 `section["placementPinView"]`，在 `_cmd_checkup_run` 首次 `_write_checkup_report` 调用处传 `placement_pin_view=model`，并在 `_write_checkup_markdown` / `_write_board_report` 追加可选 Markdown 小节。不改 argparse、命令参数、退出码或 `contracts/cli/v1.json`。
- `tests/test_r3_placement_net_view.py`（新建）：全部夹具用代码内合成 `.epro2` / `.enet` dict 写 pytest `tmp_path`，隔离 `BOARDWISE_HOME`，不依赖本地 ignored `evidence/`，不使用真实工程名（tracked 公开夹具只读对照见既有邻域测试）。

## 2. 逐维度影响面推导（全量前一次算全）

### 2.1 网表 / 成员 `net.pins`
- 代码事实：成员写入仍在原循环，条件 `if placement not in kept: continue` 未动；新视图在其后独立循环只读 `placed`/`labels`/`uf`/`nc_set`。
- 预期派生钉：`test_105_b4b_designator_membership.py` 的成员唯一性 digest、`test_107_dup_net_unproven.py` 的 unproven 名单、`test_040_page_scope.py` 的 `_signature` SHA-256 全部不变。

### 2.2 net / group / edge（连通分组、跨板/跨页边）
- union-find `uf`、`segments`、`wire_groups`、`unproven_edges`、`cross_board_designators` 均在新代码之前算完且不被新代码修改；`placement_pin_view` 是纯下游只读投影。
- 多板：`BoardModel.repeated_designators()` 含 `cross_board_designators`，但本视图键集合明确只用 `duplicate_designators ∪ cross_page_designators`，故跨板同名不混入。

### 2.3 model digest / 序列化 / 拷贝（grep `asdict(`、`replace(`、`model_digest` 结论）
- 全仓 grep 结论：
  - `model_digest` 在 `src/` 中 0 命中；`src/boardwise/core/model.py` 无 `asdict(`/`to_dict(` 方法；
  - `cli.py:37097` 的 `_model_fingerprint(model)` 只读 `model.nets`/`net.pins`；`test_105` `_membership_digest` 只读 `net.pins`；`test_040` `_signature` 只读 `components`/pin.net/`nets`；`engines/checkup.py:5323` 的 `triage_context_hash` 只哈希 finding slot 的披露字段（`key`/`severity`/`text`/`rule_id` 等），不哈希 `DesignModel` 字段——全部**不含新字段**，contextHash 与模型摘要不变；
  - `asdict(` 在 `src/` 的命中均为 `Finding`/link/row（`review.py:727`、`cli.py:14472` 等），无 `asdict(DesignModel)`；
  - `dataclasses.replace`：`core/pcbreturn.py`/`partkind.py`/`designintent.py` 不作用在 `DesignModel` 上；`copy.deepcopy(model)` 深拷贝新字段；
  - `core/compare.py:539` `reconcile_names` 手工 `DesignModel(raw=...)` 重建并只拷贝 4 个既有安全字段（同样不拷 `duplicate_placement_flags`），新字段默认 `{}`，行为可预期且不崩溃（`test_080_reconcile_names.py`/`test_104_b4a_reconcile_roles.py` 回归验证）；
  - `core/modeljson.py`（`boardwise.canonical-model/1`，PCB 层声明）与 `core/boardjson.py`（PCB 板级批次合同）是封闭字段集的 PCB 合同，**不序列化原理图 `DesignModel` 字段**，无需也不许本批改动；`core/netlist.py` 的 `NetlistView` 按 `components`/`nets` 显式读字段，不枚举 dataclass fields，不受影响。

### 2.4 report / markdown / completion / verdict
- `report.json`：`board_report` 新增可选键 `placementPinView`；schema `contracts/json/review-report-v1.schema.json` 中 `board_report` 为 `type: object` + `properties`（`frontPage`），无 `additionalProperties: false`，现有校验直接通过。
- 其它顶层节（`summary`、`completion`、`conclusion`、`findings`、`model`、`source` 等）代码路径不读 `placement_pin_view`/`placementPinView`，值不变。
- 无重号时 `board_report` 不写键、`report.md`/`board-report.md` 不追加文本 → 既有报告逐字节不变。有重号时 `board_report_section` 既有键（`verdict`/`frontPage`/`questions` 等）与 `board-report.md` 原有正文前缀逐字节不变，只在末尾追加独立小节。
- `_write_checkup_report` / `_derive_checkup_report_sections` 新参数为 keyword-only 且默认 `None`：既有位置调用兼容；re-gate 路径靠 `report["board_report"]` 内已持久化的 `placementPinView` 深拷贝保留。

### 2.5 crossView
- crossView 读 `pin_wires`（`binding`/`pins`/`wires`）与 `components`/`nets`；`pin_points` 只写 `placement in kept`，本批不改该行也不改 `pin_wires`。新增字段不被 crossView 读取。

### 2.6 unproven / NC
- `unproven_nets` / `unproven_reasons` 在 107 与 038Q18 两段循环写入，本批视图在其之前构建但不触碰 `dropped_on`、`unproven_*`；`rules/unproven.py` 的 UNKNOWN 拒判完全不变。
- NC 脚（`nc_set`）`Pin.net` 仍为 `None`，不 append 到 `net.pins`；视图里 `net: None` 如实列出并单独成组守恒。

### 2.7 CBB 块端口
- 块在实例循环开头已被 `continue` 挡在 `placed` 外，块端口命中在 `_block_port_net_hits` 单独算。视图不会包含 CBB 块实例；块端口 `unproven_reasons` 优先级不变（107 先写码，块端口只追加 detail）。

### 2.8 552 多单元
- `merged_units` 的索引全部在 `kept` 中，且重号分类循环 `if designator in merged_units: continue` 使其不进 `duplicate_designators`/`cross_page_designators`；视图显式跳过 `merged_units`，双保险。

## 3. 聚焦测试清单（L0/L1 自测）与 `IMPACT.json` L2 目标

- 机读 L2 targets 见同目录 `IMPACT.json` 的 `l2_python_targets`（含本批新测试文件与上述全部维度的既有聚焦文件，Integrator 原样用于 L2）。
- Worker 自测只经 `tools/swarm_task.py run-tests --mode quick|focused` 跑 L0/L1。

## 4. 实测汇总与越界清单（真实读数）

- 新测试文件 L0 `quick`：`16 passed`（16 个测试函数覆盖 I1–I5、CBB、tracked DCDC、两消费者等价、re-gate 深拷贝与不可变性）。
- 本批改动文件自身（4 个源文件 + 1 个新测试文件）以外未改任何 `tests/` 既有文件。focused L1 实测汇总行（全部经 `swarm_task.py run-tests`）：
  - 批次 L1-1（parser/model/重号/unproven/552/CBB/跨页多板 17 文件）：`296 passed in 55.87s`（`focused-4e5d2a652f`）。
  - 批次 L1-2（报告/Markdown/verdict/分诊/schema/合同/owner/治理与 `_checkup_report` 直接调用方 22 文件）：`726 passed`（`focused-a1b3e818d6`，252.70s）。
  - 批次 L1-3 中除 `test_621d3`/`test_621d6` 外的 21 个文件：`603 passed, 9 skipped`（包含在同轮 `68 failed, 603 passed, 9 skipped` 内，68 个失败全部经核实是 worktree 缺 Rust 二进制导致的 `ReviewMathBackendError ... no binary is there`）。指定 `BOARDWISE_RUST_BIN` 后主仓二进制后补测 `621d3`/`621d6`：`74 passed, 8 skipped`（`focused-f6c2bd06d0`）。
- `IMPACT.json` 的 `l2_python_targets` 共 61 个文件（含本批新测试与全部受影响维度的聚焦文件），供 Integrator 合并后在主仓直接用于 L2。

### 4.1 越界未改测试红清单（全部位于白名单外，Worker 零修改）

1. **A 类：`dataclasses.asdict(model)` 新增键派生的模型哈希钉（19 个 nodeid，本批字段使其哈希再变，且基线钉在本批前已偏离）**
   - 涉及文件（4 个，其中 `d6`/`e2` 引用 `d4` 的 `MODEL_ANCHORS`）：
     - `tests/test_621d3_design_connectivity.py`（5 nodeid，自身 `ANCHORS`）：`test_off_starts_no_process_and_keeps_its_hash`、`test_require_asks_once_per_document_after_the_declarations_batch`、`test_require_reproduces_the_full_model_of_every_anchor[LLC]`、`test_require_reproduces_the_full_model_of_every_anchor[ROBOT]`、`test_require_reproduces_the_full_model_of_every_anchor[SECOND]`。
     - `tests/test_621d4_pcb_design_library.py`（5 nodeid，`MODEL_ANCHORS` 定义处）：`test_off_build_keeps_the_model_and_starts_no_process`、`test_require_asks_one_pcb_board_batch`、`test_require_reproduces_the_library_and_the_model_of_every_anchor[LLC]`、`test_require_reproduces_the_library_and_the_model_of_every_anchor[ROBOT]`、`test_require_reproduces_the_library_and_the_model_of_every_anchor[SECOND]`。
     - `tests/test_621d6_pcb_board.py`（4 nodeid，import `MODEL_ANCHORS`）：`test_a_fresh_build_asks_one_pcb_board_batch`、`test_require_fills_the_same_context_and_keeps_the_geometry[LLC]`、`test_require_fills_the_same_context_and_keeps_the_geometry[ROBOT]`、`test_require_fills_the_same_context_and_keeps_the_geometry[SECOND]`。
     - `tests/test_621e2_auto_model.py`（5 nodeid，import `MODEL_ANCHORS`）：`test_auto_success_is_require_byte_for_byte`、`test_a_binary_that_never_runs_starts_no_process_at_all[no-binary]`、`test_a_binary_that_never_runs_starts_no_process_at_all[wrong-version]`、`test_the_fallback_is_a_python_build_and_asks_nothing_further`、`test_a_document_scoped_fallback_undoes_the_discarded_walk`。
   - 旧钉值 / `base_sha` 原值 / 本批后新值与完整独立推导表见同目录 `INTEGRATOR-NOTE.md` §1（核心三行：`ROBOT` `be8e59fd…` → base 实测 `6ec72fa8…` → 本批 `ac3b782e…`；`LLC` `915d6a16…` → base `ea28b524…` → 本批 `c815b2a4…`；`SECOND` `ba1f81d4…` → base `feed7d12…` → 本批 `2f885f3f…`）。
   - 独立推导证明：这些模型的 `placement_pin_view` 均为 `{}`；本批 `asdict` 剥掉 `placement_pin_view` 键后哈希精确回到 base 实测值 `6ec72fa8`/`ea28b524`/`feed7d12`（与 pristine `base_sha` 完全相等），且递归剥掉 `placement_pin_view` 后整个模型 `asdict` 与 pristine 完全相等——证明模型数据零移动，只有 `asdict` 新增顶层键改变了哈希。同时注意这些锚在 `base_sha` 上原本就已不等于旧钉（既有陈旧钉），Integrator 可一并裁定同步。

2. **B 类：已证与本批零移动的既有基线红（1 个 nodeid）**
   - `tests/test_621d7_voltage_spacing_rule.py::test_the_robot_fixture_is_byte_identical_in_both_modes`：pin `ROBOT_SHA256 = 55ef17c4519c1a761f24d63f5d06d2debb86b105b9d1989d641b61cbf4d2a71c`；pristine `base_sha`（补齐 `blocklib`/`contracts` 镜像）与本批代码实测输出哈希**逐字节相同**均为 `3d47baad4aa9784805bc0611604db8fce7599f967427a071e269df6fc44fc1bc`，均不匹配旧钉。Worker 未改该文件，交 Integrator 按既有基线红归属披露。

### 4.2 本 worktree 环境限制导致的未执行/环境红（非代码回归，已给出主仓证据）

- `tests/test_540c_differential.py`（以及未选入的 `test_540c_generator_validation.py`）：`run-tests` 预检在 pytest 启动前拒绝（`未启动测试`），原因为 `core.autocrlf=true` 使新 worktree 把 `tests/fixtures/drawapply/{divider.circuit.json,divider.presentation.json,library.json}` checkout 为 CRLF，SHA-256 不等于 `contracts/differential/manifest.json` 的 LF 哈希。`git status` 显示这些 fixture 干净、Worker 全程未碰。只读 `release_preflight.check(Path("E:/boardwise"), full=False, components=set(), targets=["tests/test_540c_differential.py"])` 在**主仓返回 `[]`**（预检通过），故保留在 `l2_python_targets` 供 Integrator 在主仓 L2 执行。精确哈希对照见 `INTEGRATOR-NOTE.md` §4。
- 未设 `BOARDWISE_RUST_BIN` 时 worktree 默认二进制查找路径找不到 `boardwise-cli.exe`（`621d3`/`621d6` 报 `ReviewMathBackendError: ... no binary is there`），主仓存在 `E:\boardwise\rust\target\release\boardwise-cli.exe` 默认路径可找到。

