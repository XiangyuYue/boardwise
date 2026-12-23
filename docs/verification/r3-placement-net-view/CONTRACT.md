# R3 并列实例级网络视图公开合同（shared 集成锁）

- 批次：`r3-placement-net-view`；分支：`task/r3-placement-net-view`；基线 `base_sha`：`d6842f37cd55929c1070687d62ffbdb402c6a80b`。
- 合同标识：`boardwise.placementPinView/1`（JSON 摘要内 `contract` 字段与 `version: 1`）。
- 性质：facts-only 并列事实披露。`net.pins`、`model.components`、`model.nets`、`model.unproven_nets`、`unproven_reasons` 与按网规则的 UNKNOWN 拒判**一字不改**；本合同不洗任何结论、不改变任何规则 verdict / severity / finding / 退出码。

## 1. 模型字段 `DesignModel.placement_pin_view`

- 声明位置：`src/boardwise/core/model.py` 的 `DesignModel` 末尾字段（`BoardModel` 继承）：
  `placement_pin_view: dict[str, list[dict[str, Any]]] = field(default_factory=dict)`。
- 填充位置：`src/boardwise/parsers/schematic.py` 的 `_fill_board_model`（即 board 级模型：`build_schematic_model` 返回的单板 `BoardModel` 与 `build_project_model` 的每个 `project.boards[i]`）。
- 键集合（闭集不变量）：**恰好等于** `set(model.duplicate_designators) | set(model.cross_page_designators)`（且每个值 `len >= 2`）：
  - 含同页重号（`duplicate_designators`）与同板跨页重名（`cross_page_designators`）；
  - **不含** 552 多单元（`merged_units`，它们本就进入 `kept` 且不进入上述两个重号集合，双保险跳过）；
  - 不含普通无重号器件；不含 `cross_board_designators`（跨板同名不是本板内重号）；
  - 不把 CBB 块端口截断（`TRUNCATED_BY_BLOCK_PORT`）混入本重号视图——CBB 块不是 `Component`（038Q17），块端口截断只走既有 `unproven_nets`/`unproven_reasons`，本视图不新增块条目；
  - 字典键按 `designator` 字符串升序插入（确定性顺序）。

### 1.1 每个放置实例字典（封闭 7 键）

| 键 | 类型 | 定义与来源 |
|---|---|---|
| `instanceKey` | `str` | 板内唯一且稳定的实例键。优先取该 placement 自身 `Unique ID` ATTR（strip 后非空），其次取 COMPONENT 记录 envelope `id`（`inst.record_id`，strip 后非空）；若候选为空或在本板已出现，追加确定性后缀 `#2`/`#3`…（空 base 用 `placement@<pageUuid>` 作 base）直到不与本板任何已分配键相同。**同 `Unique ID` 或缺 `Unique ID` 的多副本绝不互相覆盖**。跨板场景用 `(boardUuid, instanceKey)` 二元组定位。 |
| `designator` | `str` | 该 placement 的位号（等于外层字典键）。 |
| `pageUuid` | `str` | `str(inst.page)`，该实例所在 `SCH_PAGE` uuid，与 `duplicate_placement_flags` 的 `page` 同源。 |
| `inNetPins` | `bool` | **实例属于解析器 `kept` 集合**（`placement in kept`，对非 552 重号即首放置实例），其非 NC 命名脚允许写入 `net.pins`。精确逐脚关系：① `inNetPins == True and pin.net is not None` **蕴含** `(designator, pin.number) ∈ model.nets[pin.net].pins`（`_fill_board_model` 对 `kept` 的非 NC 命名脚必 append）；② 该实例自身**从不向 `net.pins` 贡献任何成员**：当 `inNetPins == False` 时 `net.pins` 中即使出现 `(designator, pin.number)`，也只可能来自该位号的 kept 首放置（例如副本 pin1 与首放置同落 `SHARED_NET` 时，`SHARED_NET.pins` 里 `("R1","1")` 仅一条且来自首放置，`inNetPins` 仍为 `False`）。这也是本字段定义为实例级「属于 kept 放置」而非逐脚「在 net.pins 中出现」的原因：逐脚是否因 NC 而缺由 `pin.net is None` 精确表达，而成员元组不携带 placement 身份。 |
| `pins` | `list[dict]` | 该 placement 自己的全部引脚（来自该 placement 自身 `symbol`/`_unit_of` pin 展开 + 其 cluster 的 union-find `labels`/`uf` 与 `nc_set` 解析结果，**绝不从 `model.nets[name].pins` 反推**）。每脚封闭 3 键：`number: str`、`name: str`（pin name，无则 `""`）、`net: str | None`（NC 或无网名为 `None`，与 `Pin.net` 一致）。顺序按 pin `number` 字典序。 |
| `addIntoBom` | `str | bool | None`（JSON 原样） | 该 placement 自身 `Component.props` 的 `Add into BOM`（已含实例优先、库回退），与 `duplicate_placement_flags[i]` 的 `add_into_bom` 逐项相等；缺键为 `None`（对应 `has_add_into_bom=False`），不猜布尔、不转字符串。 |
| `convertToPcb` | `str | bool | None`（JSON 原样） | 同上，对应 `Convert to PCB` 与 `convert_to_pcb`。 |

### 1.2 列表顺序

- 每个 `designator` 的实例列表顺序 = board 内 placement 遍历顺序（`_fill_board_model` 中 `placed` 下标顺序，即板切片 `split.instances` 的原始记录遍历顺序），与 `duplicate_placement_flags` 列表**严格同序**（测试逐项对齐 `pageUuid == page`、`addIntoBom == add_into_bom`、`convertToPcb == convert_to_pcb`）。

## 2. 各解析/合并路径口径

| 路径 | `placement_pin_view` 口径 |
|---|---|
| `.epro2` 离线 `build_schematic_model` / `build_project_model`（含 `checkup --file` 离线档 `product_only=True`） | 按 §1 填充；`product_only` 在实例分支前剔除的「BOM 与 PCB 均明确不投」实例同样不进 `placements_seen`/`placed`，故键集合不变量仍成立。 |
| 合成多页记录打包的 `.epro2`（单板多页 / 多板多页） | 与 `.epro2` 同路径填充：跨页重名在**所属 board 的模型内**合并列出该位号在该板全部页上的实例（口径与 `duplicate_placement_flags` 一致，键集合只含本板重号集合）。 |
| `.enet`（`parsers/enet.py`） | 保持默认 `{}`。`.enet` 按内部 uid 建 `components`、重号走既有 `skip_product_entry`（标 `unproven_nets`），本批不改动 `.enet` 解析器，空视图不产生报告键。 |
| `per-page` 在线逐页合并 `_merge_schematic_models`（`cli.py`） | 保持默认 `{}`，与 `duplicate_placement_flags` 在该合并函数中的既有口径完全一致（`core/model.py` `duplicate_placement_flags` 注释明确「left `{}` by per-page merges」）：单页导出模型各自没有同页重号，合并层不反推各实例 `inNetPins`，因此也不为 `cross_page_designators` 编造视图。报告不写 `placementPinView` 键。 |
| `core.compare.reconcile_names` | 该函数在 `core/compare.py` 内重建新 `DesignModel` 并手工拷贝既有 4 个安全字段（同样未拷贝 `duplicate_placement_flags`），本批不改 `core/compare.py`；重建结果 `placement_pin_view == {}`，不冒充保留了原板实例投影。 |

## 3. 纯函数投影 `engines/review.py`

### 3.1 `placement_pin_view_summary(view_or_model)`

- 签名：`placement_pin_view_summary(view_or_model: Any) -> dict[str, Any] | None`。
- 接受的输入（三种等价入口，结果完全一致）：
  1. `DesignModel` / `BoardModel`：读取其 `.placement_pin_view`；
  2. `ProjectModel`：汇总 `project.boards` 各板的 `.placement_pin_view`（见多板口径）；
  3. `dict`：直接就是 `.placement_pin_view` 映射 `{designator: [instance_dict, ...]}`。
  其它类型或 `None` 返回 `None`。
- 省略规则：视图过滤后为空（没有任何非空实例列表的位号）时返回 **`None`**，绝不返回零填充占位字典；调用方因此完全不写报告键。
- 纯只读与不可变性：不修改输入模型或 dict；每次返回全新构造的 dict/list（`pinRef` 元素均新建 dict，字符串标量不可变）。修改返回 summary 的任何嵌套部分不影响模型或后续调用结果。
- 多板口径：与 `_checkup_model_section` 的多板计数求和约定一致，顶层与各 `designator` 计数为跨板求和，`designators` 按位号字符串分组（同一字符串在多块板都重号时合到一组），但每个 `pinRef` 携带 `boardUuid`、`pageUuid`、`instanceKey`，实例永不跨板混淆。
- 输出封闭键集合：

```text
summary（9 键）:
  version: 1
  contract: "boardwise.placementPinView/1"
  note: 固定披露文案（见 §4）
  designatorCount: int            # == len(designators)
  placementCount: int             # 全部实例数 Σ len(instances)
  droppedPlacementCount: int      # 其中 inNetPins == False 的实例数
  totalPinCount: int              # 全部实例的 Σ len(pins)（守恒基准）
  droppedPinCount: int            # 所有 inNetPins == False 实例的 Σ len(pins)
  designators: list[entry]        # 按 designator 升序
entry（6 键）:
  designator, placementCount, droppedPlacementCount, totalPinCount, droppedPinCount, byNet
byNet 行（3 键）:
  net: str | None                 # None 表示 NC/无网名脚，固定排在字符串网名之后；字符串网名按字典序升序
  keptPins: list[pinRef]          # 该 designator 下 inNetPins == True 实例中 net 等于本行 net 的脚
  droppedPins: list[pinRef]       # 该 designator 下 inNetPins == False 实例中 net 等于本行 net 的脚
pinRef（5 键）:
  instanceKey, number, name, pageUuid, boardUuid   # 单板 DesignModel/dict 输入 boardUuid 恒为 ""；仅 ProjectModel 聚合填各板 board.uuid
```

- 守恒不变量（测试钉住）：
  - 每个 `entry`：`Σ_row (len(row.keptPins) + len(row.droppedPins)) == entry.totalPinCount`，且 `Σ_row len(row.droppedPins) == entry.droppedPinCount`（被排除副本的每一只脚都在 `droppedPins` 中，kept 脚不混入）；
  - 顶层：`placementCount == Σ entry.placementCount`、`droppedPlacementCount == Σ entry.droppedPlacementCount`、`totalPinCount == Σ entry.totalPinCount`、`droppedPinCount == Σ entry.droppedPinCount`、`designatorCount == len(designators)`；
  - 对生产模型，`view` 中 `Σ len(inst.pins)` == 该视图全部放置实例的引脚总数（无重号模型 summary 为 `None`）。

### 3.2 `render_placement_pin_view_markdown(summary)`

- 签名：`render_placement_pin_view_markdown(summary: dict | None) -> str`。纯函数：输入 `None` 或非 dict 或空 `designators` 返回 `""`；否则返回以 `## 重复位号放置实例网络视图（并列事实披露）` 开头的 Markdown 小节文本（末尾带一个 `\n`，不带首尾多余空行）。不读全局状态，不修改输入。

## 4. 报告与 Markdown 挂载（`cli.py` 最小 hunk）

- JSON 挂载点：`report["board_report"]["placementPinView"]`。
  - `cli.py` 的 `_derive_checkup_report_sections(report, *, placement_pin_view=None)` 在调用 `board_report_section(report)` 之后写入 `section["placementPinView"]` 再赋给 `report["board_report"]`：
    - 显式传入 `placement_pin_view`（模型或视图 dict）时：调用 `placement_pin_view_summary(placement_pin_view)`，非 `None` 则写入，为 `None` 则不写（显式空视图不沿用旧值）；
    - 未传 `placement_pin_view`（默认 `None`，来自磁盘 `report.json` 的 re-gate 路径，如 `need-datasheet`/`triage`/`triage-batch`/`review finalize`/`review-evidence`）：若原 `report["board_report"]` 已有非空 dict 类型的 `placementPinView`，深拷贝保留；否则不写。因此无重号旧报告 re-gate 后仍逐字节无新键。
  - `_write_checkup_report(out_dir, report, *, placement_pin_view=None)` 透传该可选参数。`cli.py` 离线/在线 checkup 主报告生成处（`_cmd_checkup_run` 的首次 `_write_checkup_report`）显式传 `placement_pin_view=model`，覆盖 `DesignModel` 与 `ProjectModel`。
  - 不改 `engines/checkup.py` 的 `board_report_section` / `board_report_verdict` / `conclusion_section`：`verdict`、`conclusion`、`completion`、`summary`、退出码完全不读新键。
  - 控制台 `board_report` 打印（`_cmd_checkup_run` 中原有 `board_report_section(report, modules=modules)` 局部变量）不改。
- Markdown 挂载点：
  - `_write_checkup_markdown`（`report.md`）：当 `report["board_report"]` 含非空 `placementPinView` 时，在 `render_report_markdown(report)` 结果末尾追加 `render_placement_pin_view_markdown(...)` 小节；无该键时写入文本与旧版**逐字节相同**。
  - `_write_board_report`（`board-report.md`）：`render_board_report(report)` 正常返回且存在非空 `placementPinView` 时同样追加；渲染失败 fallback 分支与无 `placementPinView` 分支保持原文逐字节不变。
  - `engines/checkup.py` 的 `render_report_markdown` / `render_board_report` 不在白名单内，**未修改**；直接调用这两个 `checkup.py` 函数不会印出本小节（见 `INTEGRATOR-NOTE.md`）。
- 固定披露文案（JSON `note` 与 Markdown 首段引用块均含此原文）：

> 并列事实披露：`net.pins` 仍只含首放置，相关网仍按截断判 UNKNOWN；此处列出各放置副本自身的引脚-网络归属供人工核对

## 5. 公开合同调用方与两个实际消费者的等价性

- 实际消费者 A（离线整板报告生产者/报告 JSON 与 Markdown 读者）：`boardwise checkup --file <.epro2> --out <dir>`（`_cmd_checkup_run`）产出 `report.json` 的 `board_report.placementPinView`、`report.md` 与 `board-report.md` 附加小节。
- 实际消费者 B（实例级核对脚本/纯函数消费方）：调用 `boardwise.engines.review.placement_pin_view_summary(board)` 或 `placement_pin_view_summary(board.placement_pin_view)` 获取 `byNet` 完整实例脚清单做人工/自动核对（如验证副本 2 落在 `VCC` 而 kept 落在 `GND`），无需解析整份报告。
- 等价性验收（测试钉住）：
  1. `placement_pin_view_summary(board) == placement_pin_view_summary(board.placement_pin_view)`（单板模型输入与 dict 输入等价，`boardUuid` 均为 `""`）；
  2. 同一输入经 `cli.main(["checkup", "--file", ..., "--out", ...])` 落盘的 `report.json["board_report"]["placementPinView"]` == `placement_pin_view_summary(model)`（其中 `model` 为 checkup 加载的同一类型模型对象，测试用生产 `cli._load_model` 或等价加载器取同型对象比对）；
  3. 报告重读走 re-gate（不传 `placement_pin_view` 调 `_write_checkup_report`）后 `placementPinView` 保持深拷贝相等，且篡改返回值不影响模型原对象。

## 6. 行为基线与回退方式

- 行为基线：`main` `d6842f3`（R1 分桶披露、R2、1223 三档装配分诊 `duplicate_placement_flags`、105/107 截断与 UNKNOWN 拒判、552 多单元合并、038Q18 CBB 块端口截断）。本批开工实测基线聚焦读数见 `REPORT.md`。
- 回退方式：
  - 运行时/消费者级回退：删除 `report["board_report"]["placementPinView"]` 或将模型 `placement_pin_view` 置 `{}` 即回到旧行为；任何不读该字段的旧调用方（含全部 `BUILTIN_RULES`、`run_review`、compare、crossView、digest）行为完全不变。
  - 代码级回退：Integrator `git revert` 本批提交即可完整回退；无数据库、无落盘 sidecar 格式、无 CLI 参数或配置文件迁移。

## 7. Negative control（五条「不该变的必须不变」）

1. **NC-1（`net.pins` 与成员归属不变）**：同一含第 2+ 副本跨接异网的输入，解析后 `model.nets[name].pins` 与 `Component.pins` 和未开视图（或清空视图）结果完全一致；第 2 副本的 `(designator, pin)` **不在** `net.pins` 中，每个 `(designator, pin)` 仍最多属于一个网；但新视图 `pins` 能看到该副本实际的 `pin→net`（正交对照：截断仍在、信息不再丢）。
2. **NC-2（`unproven` 与规则拒判不变）**：`unproven_nets`、`unproven_reasons` 不变，截断网仍在 `unproven_nets` 中；生产 `run_review`（默认全部 `BUILTIN_RULES`）的 `findings`（rule_id/severity/target/message/board 多重集与序列）与「深拷贝并清空 `placement_pin_view` 后」的 `run_review` 输出完全相等；报告 `completion.verdict`、`conclusion`、`summary`、`exitCode` 与清空新字段基线一致。
3. **NC-3（组件表/规则表/1223 flags 不变）**：`model.components` 键集合不变（不出现 `R1#2` 等键），`len(BUILTIN_RULES)` 不变，`duplicate_placement_flags` 逐字节不变。
4. **NC-4（无重号零痕迹）**：普通无重号模型 `placement_pin_view == {}`、`placement_pin_view_summary(model) is None`；`board_report` 不含 `placementPinView` 键；`board-report.md` 与 `report.md` 与未接入视图逐字节一致；对既有含重号报告仅做「清空 `placement_pin_view` 后重跑规则/派生」对比时，除 `board_report.placementPinView` 与两份 Markdown 新增小节外所有 JSON 节完全相等。
5. **NC-5（摘要/schema/CLI 合同不变）**：模型网表指纹（`_model_fingerprint`、成员 SHA-256）不变；`placement_pin_view` 与 summary 均可 `json.dumps` 往返；带 `board_report.placementPinView` 的真实生产 `report.json` 通过 `contracts/json/review-report-v1.schema.json` 的 `tools.contract_validate.validate` 校验（0 错误）；不改 `contracts/cli/v1.json`、`contracts/json/review-report-v1.schema.json`、`contracts/differential/**`，无新 CLI 参数/子命令/退出码，`dsh-plugin` 无新工具面、无需同步改动。

## 8. 兼容矩阵（实测覆盖与未覆盖边界）

| 维度 | 本批覆盖情况 | 必须不变 / 不得声称 |
|---|---|---|
| `.epro2` 离线单板同页重号（2 副本、3 副本各自落不同网名） | **覆盖**：合成 `.epro2` 生产 `build_schematic_model` / `build_project_model` / `cli checkup --file` 实测（I1/I2/I4/I5） | 第 2+ 副本不进 `net.pins`，相关网仍 UNKNOWN；视图给全各副本自身 pin→net |
| `.epro2` 同板跨页重名（跨页 1 次/页、跨页+同页缺陷混合、多页记录顺序） | **覆盖**：跨页 `cross_page_designators` 进入视图、页列表与 `duplicate_placement_flags` 同序；同页+跨页混合归 `duplicate_designators` | 键集合恰好为两重复集合之并，不漏不多 |
| 多板 `.epro2`（两块板各自重号、两板同名 `cross_board_designators` 但各板只放 1 次） | **覆盖**：每板 `BoardModel.placement_pin_view` 只含本板重号；跨板同名不混入单板视图；`ProjectModel` summary 带 `boardUuid` 汇总 | 不按标题跨板合并 placement，不洗 `cross_board_designators` |
| 552 多单元（同 `Unique ID`+`Device`、不同 `partId` 单元 `U1.1`/`U1.2`；以及 `partId` 相同非单元对照） | **覆盖**：`merged_units` 不进视图、不截断、正常写入 `net.pins`；非单元 `partId` 相同的普通重号进视图 | 多单元物理件不被误报重号，也不进本重号视图 |
| CBB 块端口截断（`TRUNCATED_BY_BLOCK_PORT`） | **覆盖**：合成块端口压线网标 `unproven` 且原因码 `truncated-by-block-port`，不进入 `placement_pin_view`；块与同网名重号并存时不抢 `unproven_reasons` 既有优先级 | 块不被当成 `Component` 放进视图；块端口截断不改写 |
| 缺 `Unique ID` / 同 `Unique ID` / 同 `record_id` / 缺记录 `id` 的副本 | **覆盖**：`instanceKey` 均板内唯一、实例数守恒不丢副本 | 绝不因键冲突覆盖第 2 副本 |
| 装配三态（显式 yes/no 字符串、库回退、完全未声明 `None`） | **覆盖**：`addIntoBom`/`convertToPcb` 与 `duplicate_placement_flags` 逐项相等 | 不把缺省当 `False`，不转布尔 |
| NC 脚与无网名脚 | **覆盖**：NC 脚 `net is None` 且不进 `net.pins`，在 `byNet` 的 `net: None` 组守恒计入 `totalPinCount` | NC 语义与 `Pin.net` 一致，不误造网名 |
| `.enet` | **覆盖（空视图口径）**：`parse_enet` 结果 `placement_pin_view == {}`、报告不写键 | `.enet` 既有重号/`skip_product_entry`/`unproven` 行为不变 |
| `per-page` 在线逐页合并模型（`_merge_schematic_models` 离线调用） | **覆盖（函数级）**：合并模型 `placement_pin_view == {}`、`duplicate_placement_flags == {}`，不写报告键 | 与 `duplicate_placement_flags` 口径一致，不冒充逐页合并已有实例视图 |
| 离线 `.eprj3` 目录工程 | **未覆盖不承诺**（本批测试只用合成 `.epro2`；离线目录若最终走 `_fill_board_model` 共享逻辑，本批未对其目录容器入口做专项实测） | 不声称 `.eprj3` 容器实测兼容完成 |
| `.eprj2` / `.esch2` 工程容器与 V3/V4 真机导出版本差异 | **未覆盖不承诺**（合成 `.epro2` 覆盖解析器主链，未逐版本实测真实 V3/V4 导出差异） | 不声称三容器/V3/V4 全版本兼容完成 |
| live bridge 在线 `project-file` / `per-page` / `netlist` tier 与真机 checkup | **未覆盖不承诺**（`allow_bridge=false`，未连真机 bridge；`netlist` tier 走 `candidate_from_netlist` 非 `_fill_board_model`，`placement_pin_view` 为默认 `{}`） | 不把离线 `.epro2` 绿读数冒充真机 bridge 验证 |
| 多板反向锚 1：重复 PCB 不许双审（同一块板导出两次拒绝，不按标题聚合/静默去重） | **未改动该判定路径**；本批不改 PCB 双审/板身份去重代码。本批测多板模型 `placement_pin_view` 各自独立、不因同名跨板合并实例 | 本批未新增 PCB 去重测试，不冒称本批验证了 PCB 导出拒绝逻辑（由既有 PCB 归属测试守） |
| 多板反向锚 2：分歧库不许串板（同名库副本内容分歧拒绝读取） | **未改动库合流判定路径**；本批只读 `_fill_board_model` 已解析出的 pin/labels 与 `props`，不碰 `_collect_symbol_documents`/库分歧拒绝 | 不声称本批新增验证了分歧库拒绝逻辑（既有库分歧测试守） |
