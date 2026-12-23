# board-endpoints-1223 公开合同与验证基线

## 1. 范围与公开 API

生产文件只有新建的 `src/boardwise/core/board_endpoints.py`（owner 在
`contracts/module-owners.json` 登记为 `shared`）。运行时仅依赖标准库；`PadGeometry`
只在 `if TYPE_CHECKING:` 下导入，因此 `shared` 不依赖 review/draw 模块，也不改
`Net.pins`、`core/model.py`、`core/geometry.py`、`parsers/**` 或任何现有输出。

公开符号：

* `BoardEndpoint`：冻结 dataclass。
* `endpoints_from_geometry_pads(pads, *, named_designators=None, valid_component_ids=None) -> list[BoardEndpoint]`
* `endpoints_from_pcb_readback(readback) -> {"endpoints": list[BoardEndpoint], "coverage": dict}`
* `summarize_board_endpoints(endpoints, *, component_nets=(), coverage=None) -> dict`

## 2. BoardEndpoint 字段与语义

| 字段 | 类型 | 含义 |
| --- | --- | --- |
| `primitive_id` | `str` | 源焊盘 id（离线 `PadGeometry.id`；live 行 `primitiveId`，空则退回 `fields.PrimitiveId`） |
| `net` | `str \| None` | 网名；空串在提取入口归一为 `None` |
| `x`, `y` | `float \| None` | 板坐标；读不到为 `None`，绝不默认 `0.0` |
| `width`, `height` | `float \| None` | 焊盘尺寸；读不到为 `None` |
| `pin_number` | `str \| None` | 可选引脚追溯信息 |
| `component_id` | `str \| None` | 来源 placement id 或 `None`；离线显式 `named_designators` 排除的位号仍保留 id |
| `owner_kind` | `str` | 只能是 `"unassigned_pad"`（独立无归属/孤儿引用/显式排除）或 `"unnamed_placement_pad"`（无位号 placement 的焊盘/孔） |
| `hole_type` | `str` | 源形状文本（`ROUND`/`SLOT`/未说明 `""`） |
| `hole_width`, `hole_height` | `float \| None` | 孔两轴尺寸 |
| `hole_diameter` | `float \| None` | 非 SLOT 圆孔直径；`hole_type == "SLOT"` 时恒为 `None` |
| `plated` | `bool \| None` | 严格三态：`True` 镀通、`False` NPTH、`None` 未说明 |
| `effective_layer_ids` | `tuple[int, ...] \| None` | 实际占铜层；`None` 未读，`()` 读为无铜层 |

只读属性：`has_copper` 为 `effective_layer_ids` 非 `None` 且非空；
`copper_layers_unknown` 为 `effective_layer_ids is None`；
`has_hole` 与 `PadGeometry.has_hole` 同口径（`hole_width is not None or
hole_diameter is not None`）；`is_bare_mechanical_hole` 为 `has_hole and
effective_layer_ids == ()`。这些属性不参与 dataclass 相等。

`to_dict()` 固定 15 个字段键（不含派生属性），tuple 转 list、`None` 保留，可直接
`json.dumps(..., sort_keys=True)`。直接构造时 `owner_kind` 非法抛 `ValueError`；
`SLOT` 强制清空 `hole_diameter`；非 tuple 的层集合规范为 tuple。

### `None` 与 `()` 表

| 值 | 含义 | `has_copper` | `copper_layers_unknown` | 裸机械孔判定 |
| --- | --- | --- | --- | --- |
| `None` | 没读过铜层，未知 | `False` | `True` | `False` |
| `()` | 读过且明确无铜层 | `False` | `False` | 有孔时为 `True` |
| 非空 tuple | 读过，落在所列铜层 | `True` | `False` | `False` |

离线只原样转 tuple，不从 `footprint_layer_id` 推导；`SLOT` 不保留虚假
`hole_diameter`；`plated` 不把 `None` 归并成 bool。

## 3. 两个消费者与归属优先级

### 离线 `PadGeometry`

1. `(pad.component or "").strip()` 非空：默认普通器件焊盘跳过；只有调用方显式传
   `named_designators` 且该位号不在归一集合中时，保留为 `unassigned_pad`（保留
   `component_id` 供追溯）。
2. 位号为空且 `component_id` 为空/None：`unassigned_pad`。
3. 位号为空、`component_id` 非空，且显式 `valid_component_ids` 不含它（孤儿引用）：
   `unassigned_pad`。
4. 位号为空、`component_id` 非空，其余情形（含未传 `valid_component_ids`）：
   `unnamed_placement_pad`。

排序键：`(net or "", x 未知排最后, y 未知排最后, primitive_id)`，完全相同前缀再以
JSON 字典作稳定尾键。单位按来源原值携带，不做换算。

### live `pcb.readback`

* `components` 中位号为非空字符串的 `primitiveId` 进 `named_comp_ids`；位号为
  `None` 或空白字符串的进 `unnamed_comp_ids`。同 id 同时出现两类记录时视为矛盾，
  永不当作无名 placement。
* `primitives` 中含 `__meta` 键的行全部跳过，首个非空 `__meta` 深拷贝到
  `coverage["primitivesMeta"]`；只处理非元信息且 `namespace == "pcb_PrimitivePad"`
  的行，其他命名空间计入 `nonPadPrimitiveRows`。
* 归属 id 依次取 `ComponentId`、`ComponentPrimitiveId`、`ParentComponentId`、
  `PartPrimitiveId` 的首个非空字符串。`fields.Designator` 非空即按器件引脚焊盘跳过。
* 归属 id 非空：只有在 `unnamed_comp_ids` 且不在 `named_comp_ids` 才生成
  `unnamed_placement_pad`（带 `component_id`）；有名、未知或矛盾归属一律 fail-safe
  跳过，计入 `componentPadPrimitivesSkipped`，不冒充独立焊盘。
* 归属 id 为空且 `Designator` 为空才是 `unassigned_pad`。仅存在某个无名 placement
  并不构成把该行归给它的证据；对应关系必须由上述显式归属 id 键给出，绝不猜测。
* 每个通过的 `pcb_PrimitivePad` 都生成一条 `BoardEndpoint`，即使坐标/字段读不到；
  坐标缺失为 `None`，计入 `endpointsWithUnknownPosition`，不静默丢失。

字段只读确定顶层键：网名 `Net`/`net`/`NetName`；坐标 `X`/`x`、`Y`/`y`（仅有限
实数）；尺寸 `Width`/`width`/`PadWidth` 与 `Height`/`height`/`PadHeight`（不解析
形状未证实的 `DefaultPad`/`Pad` 嵌套，读不到即 `None`）；孔从 `Hole` dict
（`holeType`/`type`、`width`/`Width`、`height`/`Height`、`radius`/`Radius`、
`plated`/`Plated`）或顶层 `HoleRadius`、`HoleDiameter`、`HoleWidth`、
`HoleHeight`、`Plated`（并接受 `HoleType`/`holeType`/`HoleShape`）提取；半径换算
为直径 `2r`，非 SLOT 圆孔直径取显式直径或孔宽，SLOT 恒 `None`；`plated` 只收真正
bool，其余 `None`。`PinNumber`/`pinNumber`/`PinNo` 作为可选引脚追溯。

**单位与层诚实边界**：live 值也按原值不换算。live 可能只带单面 `Layer`/`layerId`，
不能证明整个铜叠层，因此 live 的 `effective_layer_ids` 恒为 `None`（未知），不把
单面 id 伪装成全层列表；`plated` 独立保留三态。`coverage` 固定包含：
`primitivesMeta`、`totalPadPrimitivesSeen`、`nonPadPrimitiveRows`、
`malformedPrimitiveRows`、`endpointsProduced`、`componentPadPrimitivesSkipped`、
`unnamedPlacementPadCount`、`unassignedPadCount`、`endpointsWithUnknownPosition`、
`endpointsWithUnknownNet`、`namedComponentIdsSeen`、`unnamedComponentIdsSeen`、
`contradictoryComponentIds`。

## 4. 汇总与判语

`summarize_board_endpoints` 返回固定顶层键：`version`（1）、`totalEndpoints`、
`endpoints`（排序后的 `to_dict` 列表）、`byNet`（按网名字典序）、`counts`、
`coverage`（调用方映射深拷贝原样放入；未传为 `None`）。`component_nets` 由调用方
提供“拥有至少一个器件引脚的网名集合”，本模块不 import 设计模型。

`byNet` 只含非空网名端点；`None`/空串只计 `counts.noNetEndpointCount`。每行固定
`net`、`endpointCount`、`hasComponentPins`（成员判断）、
`requiresExternalCircuitEvidence`（有端点且无器件引脚）、`statusText`。判语严格为：

* 需要板外证据：`板外端点，需外部电路证据`
* 已有器件引脚参与：`已连接器件引脚`

这是端点披露判语，不是开路 ERROR。`counts` 固定五项：
`platedHoleEndpointCount`（`plated is True` 且有孔）、`bareMechanicalHoleCount`、
`unknownPlatedCount`（有孔且 `plated is None`）、`noNetEndpointCount`、
`copperLayerUnknownCount`（`effective_layer_ids is None`）。输入乱序重排结果完全
一致，输出为纯 JSON 类型。

## 5. 双源等价边界与公开夹具发现

离线与 live 的等价测试构造同一物理事实：无名 placement 的在位孔 pad、独立自由 pad，
外加一个有名器件 pad。两边在 `primitive_id`、`net`、`x`/`y`、`width`/`height`、
`pin_number`、`component_id`、`owner_kind`、孔尺寸/形状与 `plated` 三态上逐字段相等；
该合成等价用例两边 `effective_layer_ids` 都为 `None`，因此完整
`to_dict` 与汇总（含 `byNet` 判语）也相等。

单边边界：离线已知铜层时可给出 `()`、`[1,2]` 等 tuple，live 只能诚实给 `None`；
因此已读铜层和裸机械孔判定的相关计数只在离线有确定来源时可比，live 侧标为未知。
live 入口本批仅用离线 mock readback 验证，未真机实测。

公开夹具只读扫描：`tests/fixtures` 下 14 个 `.epro2`、19 份 PCB 文档。第 2 个
夹具的第 2 份 PCB 文档包含 6 颗无位号 placement 焊盘（同一无名 `component_id`）：
4 颗 ROUND、2 颗 SLOT，全部 `plated=True`、`effective_layer_ids=[1,2]`；其中 1 颗
带名网络 `+5V`、1 颗带名网络 `GND`，其余无网名。另 2 个夹具首份 PCB 为空板。
该夹具验证提取数、逐颗字段一致性与汇总判语；测试只使用排序夹具序号，不含真实
工程文件名或代号。

多板：提取与汇总以单板为单位，本批不跨 PCB 文档合并；集成测试逐份 PCB 文档验证
（含同一文件的多 PCB 情形）。普通封装、无无名 placement/自由焊盘时返回空端点，
汇总为空，不改现有输出。CBB 不在本批范围，模块未实现任何 CBB 语义。

## 6. 行为基线、回退与负面控制

基线 `base_sha=70bdf4a5f627ca9d917894e0b58f15f1325a97cc`。改动前
`git diff --stat` 对已跟踪文件仅显示：

```text
 contracts/module-owners.json | 1 +
 1 file changed, 1 insertion(+)
```

其余新增为白名单内模块/测试/证据。经 lead 明确授权，`tests/test_owner_rules.py`
只把模块计数 `199` 改为 `200`（含相邻期望文案），不碰断言逻辑。无生产既有行为
改动。

回退方式：由 Integrator `git revert` 本批提交即可恢复旧模块清单与计数；纯新增
模块与证据，无数据迁移。负面控制：不静默丢坐标未知焊盘（保留 `None` 并计数）、
`plated=None` 不当已镀通/未镀通、单面 live layer 不冒充全叠层、不改 `Net.pins`
形状、不使用旧单层属性、不把“板外端点”写成开路 ERROR。

后续报告最小接线建议：离线报告调用
`endpoints_from_geometry_pads(board.pads, valid_component_ids={p.id for p in board.components})`
（或用 `named_designators` 按实际位号集合声明）；live 用
`endpoints_from_pcb_readback(readback)` 并沿用其 `coverage`；两者汇总时传
`component_nets`（如 `{n.name for n in model.nets if n.pins}` 或等价板级引脚网集合），
把 `byNet`/`counts` 作为并行附加披露，不改变 `Net.pins` 与既有规则输出。

## 7. 实测读数索引

* 实现前红：聚焦测试收集阶段 `ModuleNotFoundError: No module named 'boardwise.core.board_endpoints'`，`1 error in 0.24s`。
* 新合同测试：`7 passed in 1.56s`；`L1 focused passed 2.17s`。
* owner 守卫（授权计数更新后）：`16 passed`（见最终复跑记录）。
* layer 守卫：`9 passed in 22.43s`；`L1 focused passed 23.17s`。
* 189A 旧层名守卫：`10 passed in 29.58s`；`L1 focused passed 30.28s`。
* plated 邻域：`15 passed in 1.83s`；`L1 focused passed 2.54s`。
* 两项变异读数见 `mutation.md`。
