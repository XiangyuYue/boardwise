# 1223 离线 PCB 板级端点披露契约

## 范围

离线 `run_pcb_review` 对**本次新跑完成**的每块板，在
`pcb_review.boards[i]["boardEndpoints"]` 挂载该板的非普通器件脚焊盘/机械孔端点摘要。
它只是附加视图（`version: 1`），从不产生 Finding，也不改
`findings`、`checksRun`、`rules_errored`、板级 `verdict`、`conclusion`、`Net.pins`。
`board_endpoints.py`、`model.py`、`geometry.py`、规则和解析器均未修改。

不在本批范围、**未接线**：`checkup.py`、`board-report.md`、`cli.py` 的展示消费。
报告读者目前需直接读 JSON 的 `pcb_review.boards[].boardEndpoints` 才会看到它。

## 输入来源（离线 `BoardGeometry`）

- `board.pads`：`BoardGeometry.pads`，`PadGeometry` 列表；每个焊盘提供
  `id`（primitive id）、`component`（设计位号）、`component_id`（放置实例 id）、
  `net`、`pin_number`、几何/孔径/`plated`/`effective_layer_ids` 字段。
- `board.components`：`ComponentPlacement` 列表；`designator` 是位号，`id` 是放置实例 id。
  解析器在构造 `PadGeometry` 时把该实例 id 写入 `pad.component_id`（`epru.py` 的
  `component_id=comp.id`）。
- `named_designators` = 本板 `board.components` 中非空 `designator.strip()` 的集合。
- `valid_component_ids` = 本板 `board.components` 中非空 `id.strip()` 的集合。
- `component_nets` = 本板 `board.pads` 中满足以下条件的焊盘 `net` 名集合：
  `pad.component` 非空、其 `strip()` 属于 `named_designators`，且 `pad.net` 为非空字符串。
  即「该板至少有一个普通命名器件焊盘落在这个网上」。
  选用这个定义而不是 `pcb_model` 的 net pins：它与端点分类使用同一套本板器件位号词汇，
  自洽且不依赖可选的 `pcb_model`（自定义 units 或 `pcb_model is None` 时仍可计算）。
- `coverage` = `{"source": "offline-pcb-pads"}`。

## 分类语义（沿用 `endpoints_from_geometry_pads` 优先级）

1. 位号非空且属于 `named_designators` → 普通器件脚焊盘，跳过。
2. 位号非空但不在 `named_designators` → `unassigned_pad`（孤立位号，不下沉）。
3. 位号空且 `component_id` 空 → `unassigned_pad`。
4. 位号空、`component_id` 非空但不在 `valid_component_ids` → `unassigned_pad`。
5. 位号空、`component_id` 有效 → `unnamed_placement_pad`。

因此普通命名器件焊盘不会进入 `totalEndpoints` 或 `byNet`。

## `boardEndpoints` 形状

`summarize_board_endpoints` 的结果原样深拷贝写入：

- `version` = 1
- `totalEndpoints`：纳入的非器件脚端点数（空 pads 为 0）
- `endpoints`：确定排序后的端点行（`primitive_id`、`net`、坐标、尺寸、`pin_number`、
  `component_id`、`owner_kind`、孔径/`plated`/`effective_layer_ids` 等）
- `byNet`：按网名排序，每行 `net`、`endpointCount`、`hasComponentPins`、
  `requiresExternalCircuitEvidence`、`statusText`；`hasComponentPins` 即网名属于
  `component_nets`；无器件脚端点时 `requiresExternalCircuitEvidence=true` 且
  `statusText="板外端点，需外部电路证据"`，否则 `statusText="已连接器件引脚"`。
- `counts`：`platedHoleEndpointCount`、`bareMechanicalHoleCount`、`unknownPlatedCount`、
  `noNetEndpointCount`、`copperLayerUnknownCount`
- `coverage`：`{"source": "offline-pcb-pads"}`

## resume / replay

`run_pcb_review` 的 resume 分支把 checkpoint 的 `entry` 原样 `copy.deepcopy` 复用
（约 2148 行），不重新计算端点；冻结内容可能是旧 checkpoint（没有 `boardEndpoints`）
或旧运行已写入的旧摘要。本次新跑完成的单元才计算并挂载当前摘要。这是有意的
checkpoint 冻结语义，不补回历史字段。

## 不变量

同一输入下，仅是否计算/传入 `board_endpoints` 不同的两次运行，其 `findings`（序列化后）、
`rules_errored`、`entry["checksRun"]` 以及除 `boardEndpoints` 外 `entry` 的所有键完全一致。
`board.pads` 顺序打乱后 `boardEndpoints` 的 JSON 序列化逐字节相等。
`board.pads` 缺失或为空时仍返回 `totalEndpoints=0` 的有效摘要，不抛异常。

## 真实公共只读夹具负控

测试 `test_public_fixture_mechanical_endpoints_are_not_component_pads` 使用
`tests/fixtures/` 下既有公开只读 DCDC `.epro2` 夹具（测试常量 `FIXTURE`，与现有
`run_pcb_review`/`test_105_b4b_designator_membership.py` 同款公开路径），以 `rules=[]`
读取两板：

- PCB2：`totalEndpoints=0`，`counts` 全 0，`byNet=[]`。
- PCB1：`totalEndpoints=6`；`counts` = `platedHoleEndpointCount=6`、
  `bareMechanicalHoleCount=0`、`unknownPlatedCount=0`、`noNetEndpointCount=4`、
  `copperLayerUnknownCount=0`；`byNet` 两行：`+5V`（1 个端点）与 `GND`（1 个端点），
  两者 `hasComponentPins=true`、`requiresExternalCircuitEvidence=false`、
  `statusText="已连接器件引脚"`。
- 6 个端点全部 `owner_kind="unnamed_placement_pad"`、`component_id="e45"`、`plated=true`
  且都有孔。PCB1 的 `e45` 放置实例在 `board.components` 中确实存在但 `designator` 为空，
  是「未命名放置」；它有 6 个焊盘（4 个无网、1 个 `+5V`、1 个 `GND`），全部为通孔。
  测试另断言：`board.pads` 中设计位号为空白的焊盘 id 集合恰为 6 个，且与端点
  `primitive_id` 集合完全相等；所有带非空位号的焊盘均未进入端点摘要，因此没有
  普通命名器件焊盘被误判成 `unassigned_pad`。`+5V`/`GND` 的 `hasComponentPins=true`
  由其它真实器件脚支撑；4 个无网端点是真实未连网的通孔，不是分类误判。
