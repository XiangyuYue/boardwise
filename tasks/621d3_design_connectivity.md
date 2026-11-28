# 621D3 — canonical PCB DesignModel connectivity 垂切

- 母计划：`tasks/621_review_rust_migration.md` §7；前置 621A/B/C/D1/D2 已完成工作树聚焦验收。
- 状态：**D3A/D3B 实现与聚焦验收完成（工作树）；默认仍 off，未开放 auto，未跑全量**。
- 归属：shared 集成锁。只许 `off` / `require`，失败具名，不回退 Python。
- 非目标：不迁移容器、EPRU 行框、PcbContext 几何、DEVICE/FOOTPRINT/SYMBOL 原始文档解析、
  原理图 ProjectModel、CBB、unproven/pin_wires 或 livepath；不改 Finding、报告、规则判据和绘制线。

## 1. 范围与两个真实消费者

本批把 `parsers/epro2_model.py::build_design_model` 的 **canonical DesignModel 组装**迁到 Rust：
输入仍是 Python 已读出的 `PcbContext` 与库表，输出是完整 `DesignModel`。这一步不是伪称原始
EPRU parser 已完成；`device_metas()`、`footprint_titles()`、`symbol_pin_names()` 本批仍由 Python 执行。

```text
Python PcbContext + DEVICE/FOOTPRINT/SYMBOL 库表 + project_meta
  → canonical connectivity 输入（每 PCB document 一批）
  → boardwise-cli model / domain=pcb-connectivity
  → canonical components/pins/nets + raw + 空 provenance 字段
  → Python DesignModel
```

两个真实消费者：

1. `engines.review.run_review`：读取 components、pins、nets、props 与器件事实，完整 Finding 对拍；
2. `core.architecture.generate_architecture`：读取网名、成员、Pin.name 与项目 raw，markdown、section、
   intent_markdown 全对拍。

`build_design_model` 的完整 dataclass 相等是主基线；`build_board_geometry` 不经过本适配器，必须不受影响。

## 2. D3A：输入合同

新文件 `contracts/json/pcb-connectivity-input-v1.schema.json`。root 复用
`boardwise.canonical-model-input/1`，`domain="pcb-connectivity"`，`documents` 为批；每个 document
只有 `queryId/identity/connectivity`。identity 继续用 D2 的
`source/boardUuid/title/editVersion`：boardUuid 无宿主身份为空串，title/editVersion 未知为 null，
不从位置或标题发明身份。

```json
{
  "schema": "boardwise.canonical-model-input/1",
  "domain": "pcb-connectivity",
  "documents": [{
    "queryId": "pcb0",
    "identity": {"source": "public.epro2", "boardUuid": "pcb1",
                 "title": null, "editVersion": "4.1.94"},
    "connectivity": {
      "project": {"title": "public"},
      "placements": [{
        "id": "c1", "designator": "R1", "footprint": "fp1", "deviceId": "dev1",
        "attrs": {"Channel ID": "R1"}
      }],
      "pads": [{"componentId": "c1", "pinNumber": "1", "net": "GND"}],
      "padNets": [{"componentId": "c1", "pinNumber": "2", "net": null}],
      "devices": {
        "dev1": {"title": "10k", "attributes": {"Value": "10k", "Symbol": "sym1"}}
      },
      "footprints": {"fp1": "R0805"},
      "symbols": {"sym1": {"1": "A", "2": "B"}}
    }
  }]
}
```

封闭字段与身份规则：

- placement 只有 `id/designator/footprint/deviceId/attrs`；id 是 PcbContext 的 placement.id，
  designator 为 null 时回退 id；footprint 是库 uuid 或 null；deviceId 无解析结果为空串；attrs 为原对象。
- pad/padNet 只有 `componentId/pinNumber/net`；顺序分别等于 `context.pads` 与
  `context.pad_nets_by_pin.items()`。pinNumber 为空时旧逻辑跳过；net=null 是未连接，空网名不得另造。
- devices 是 uuid → `{title,attributes}`；footprints 是 uuid → title；symbols 是 uuid →
  `{pinNumber: pinName}`。它们已经过 Python 的 shape gate 与 first-wins 库读取，本批不重写这些语义。
- project 是 `source.project_meta` 的原始 JSON object，输出必须逐值回接到 `model.raw["project"]`，
  不清理路径、不补来源字段。
- queryId 非空唯一；所有表/数组顺序保持输入；未知封闭字段拒绝，attrs/attributes/project 内部的
  原始业务键允许存在。
- 上限：4096 documents、262144 work items、64 MiB、60 s。work items =
  placements + pads + padNets + devices + footprints + symbols + 所有 symbol pin-name 条目；
  Python/Rust 均在组装前计算，超限整批拒绝。

## 3. D3A：输出合同

新文件 `contracts/json/pcb-connectivity-v1.schema.json`。root 为
`boardwise.canonical-model/1`、`domain="pcb-connectivity"`，只有 `schema/domain/results`；result 只有
`queryId/identity/design`，identity 与请求逐字段相同。

`design` 只有以下八字段：

- `components`：有序数组，行字段为 `uid/designator/value/footprint/lcscPart/manufacturer/mpn/
  datasheet/props/pins/role/block`。重复 designator 按 Python dict「首次位置、最后组件」折叠；
  **本解析器的 duplicateDesignators 仍为空，不借迁移新增告警**。
- `nets`：有序数组 `{name,pins}`，pins 为 `[designator,pinNumber]` 二元组；由最终 components 的
  pin 顺序反向构建，未连接 pin 不进入。
- `raw`：当前只允许 `{"project": <输入 project>}`，不得增加来源或版本键。
- `duplicateDesignators: []`、`crossPageDesignators: {}`、`unprovenNets: {}`、
  `unprovenReasons: {}`、`pinWires: null`：这些是 PCB 单文档读取的现有结果，不是把未知说成已证明；
  响应若填入任何非空 provenance 数据，Python 必须拒绝。

每个 pin 只有 `number/name/net`：name 未命名为空串，net 未连接为 null；role/block 当前恒 null。
props 保留原始 JSON 值类型，并严格按旧顺序/覆盖规则生成：

1. 先 DEVICE attributes，再由 placement.attrs 覆盖；
2. `Device=deviceId`、`DeviceTitle=device.title 或 ""`、`Footprint=footprint uuid 或 ""`、
   `FootprintName=解析后的封装名`；
3. value = clean(DEVICE.Value) 或 DEVICE.title；footprint 优先 FOOTPRINT title，缺失时
   clean(placement.attrs["Origin Footprint"])；lcscPart/manufacturer/mpn/datasheet 对应既有键；
4. clean：None → ""，标量按 Python 等价 str+strip；`""/"null"/"NULL"/"None"/"-"` → ""；
   Symbol 也经 clean 后再查 symbols。数组/对象属性值的 Python repr 不在本切片支持，
   `require` 必须具名拒绝，off 的旧 str 行为不变，不得静默改成 JSON 拼写或宣称这类输入等价。

Pin 组装必须逐点复刻 `_group_pins`：

- 先 pads 后 padNets；每 component 的首次 pin 建立，重复 pin 只在原 net=null 且新 net 非 null 时补网；
- name 由 placement → deviceId → DEVICE.Symbol → symbols 表取得，缺任一环为空串；
- 无 placement 的孤立 pad/padNet 不生成组件或网成员；
- 每个组件的 pins 按 `_pin_sort_key` 稳定排序：Python int 可解析者在前并按整数，其余按字符串在后；
  相同 sort key 保持首次顺序。Rust 支持可选符号、任意长度 ASCII 整数与周边空白；
  非 ASCII numeric 采用 `char.is_numeric()` 的**保守拒绝**（包括 Python 本会走字符串分支的 `²`），
  require 失败而不静默换字典序，off 保持原行为。

## 4. Python 适配与进程纪律

新增 shared `core/designjson.py`，复用 `modeljson.Identity` 与 `core.reviewmath.run_document`，
不另造 runner/mode/env。它负责输入校验、响应封闭校验和 DesignModel 重建，owner 169→170。

`build_design_model`：

- `off` 完全走旧 `_group_pins` + 组件循环，零 Rust 进程，monkeypatch 面不变；
- `require` 仍先取得同一 PcbContext 与三份 Python 库表，再每 document 一个 model 批，直接消费返回的
  DesignModel；无 PCB document 时保持原 empty model + raw.project，不起进程；
- 缺二进制、超时、非零、stderr、坏 JSON、错 schema/domain/queryId/identity/project、空 provenance
  被篡改、错字段/类型/顺序都具名失败，绝不回退 Python。
- 多板由既有 `run_pcb_review` 逐 document 调用，每个 context/design model 各一批；重复 PCB 与分歧库
  仍在 eprj3 adapter 拒绝，不在本层去重或合流。

错误面沿用：`boardwise.cli-result/1`、`command=model`、`BAD_REQUEST`、exit 2；usage 仍是纯文本。

## 5. 冻结公开基线

哈希口径：Python `dataclasses.asdict(model)` / Finding dataclass 列表 / architecture 三产物。
architecture 的键固定为 `{"markdown": result.markdown, "section": result.section,
"intent_markdown": result.intent_markdown}`；三份载荷均 `sort_keys=True`、紧凑 UTF-8 JSON、
`allow_nan=False`。canonical 传输数组不是这一哈希的形状，验收必须先重建 dataclass 再比较。
（早期探针曾把第三键写成 camelCase `intentMarkdown`，那只是另一份哈希输入，现统一为 Python
属性名蛇形拼写，不改 architecture 本身。）

| 公开样本 | model 规模 | model SHA-256 | 两消费者基线 |
|---|---|---|---|
| ROBOT | 49 components / 46 nets / 231 pins / 186 connected / 223 named | `be8e59fde708643bd85af1d692fb408aa00f2ce2637fafe9b07a8b879372bdf4` | 9 findings，SHA `ab0d2f752c12283e1bee1ffe3441b7f8e4a87eb0817defc2fec2a01c1a6efede`；architecture 152 slots，SHA `cda57154a5da4dc1eed0c1d7b9f7b87c694f1ce9f7781c5f8418d416b7996114` |
| LLC | 47 / 25 / 118 / 103 / 118 | `915d6a168f52919d98ecb2bbb4a179e1d275f9c7b2c34adfca61ee549918898e` | 0 findings；architecture 0 slots，SHA `f0f0ab1616e5db0bdffc170de9e2b0463d329bbbc20ee4f0106c61dd1e7eb8e1` |
| 第二公开板 | 122 / 87 / 490 / 418 / 490 | `ba1f81d41d87e079b3aeedcf6ea90d85789db1020d079b2ac3dbc5b5e94935f9` | 55 findings，SHA `37b14dd28e6dc9499881a8814b80cdd55e05bf5fa5389c9f3465d10739d6ad70`；architecture 268 slots，SHA `225e2a925a0feef60a78249a75270462a885afeea0d726503885e1f83a807985` |

ROBOT 输入规模：60 devices / 40 footprints / 59 symbols / 221 pads / 233 padNet pins。
这些真实库表仍由 Python 读取，不得写成 Rust 已解析 60 个 DEVICE 文档。

## 6. 验收矩阵与 negative control

| 维度 | 本批覆盖 | 必须不变 / 不得声称 |
|---|---|---|
| V3 / `.epro2` | ROBOT、LLC、第二公开板完整 model + 两消费者 off/require | 不声称 V3 真机、原始库 parser 已迁移 |
| V4 / `.eprj3` | 用 038F4 合成单板/双板补齐 placements/pads/libs，验证逐板身份与 model 相等 | 不声称真实 V4 多板或 CBB 已覆盖 |
| `.eprj2` | 既有边界不动，未覆盖 | 不外推 |
| 在线 / 离线 | 仅离线 | 不声称 connector/宿主网表一致 |
| 单 / 多板 | 单板一批、合成双板逐板各一批 | 重复 PCB 不双审、分歧库不串板仍由 038P1 拒绝 |
| 普通器件 / CBB | 普通 placements；CBB 未覆盖 | 不把空 CBB provenance 当作块内部已展开 |
| 重复位号 / unproven / pin_wires | 只钉 PCB 当前「dict 折叠 + 空 provenance + null pin_wires」 | 不把原理图重复位号/跨页规则或跨视图几何偷运进来 |

negative control：off 零进程；无 PCB 零进程；其余 BoardGeometry 不变；重复 designator 不新增告警；
孤立 pad 不成网；空 body/缺库不造名字；D2 declarations、621A/B/C/D1 与旧 17 case 不变。

## 7. 实施与验收

1. 新 `core/designjson.py`、Rust `connectivity.rs` 与 model domain 分派、两份 schema、
   `tests/test_621d3_design_connectivity.py`；`epro2_model.py` 只加 canonical 输入与 require 分支。
2. 聚焦：新批、epro2_model、architecture/review 邻域、038F4/F5/P/P1、621A/B/C/D1/D2、540c、
   owner/layer/doc/hygiene；不默认全量。Rust fmt/Clippy/workspace test。
3. 合成负例：重复位号/脚、补网顺序、自然脚序与任意长整数、缺库/缺 Symbol、孤立 pad、
   空 PCB、错 project/provenance/identity/字段/类型/queryId、超 work items/bytes、超时与非零。
4. 主代理至少两项变异先红后 cp+SHA 恢复：建议重复 pin 补网、位号折叠顺序、Pin.name 丢失、
   off 误走 Rust、provenance 非空被接受。
5. 性能：ROBOT build_design_model off/require 交替四轮去首对，记录 median、进程数、输入 work items
   与字节数；不预设加速，默认仍 off。
6. 完成只表示「PCB DesignModel 在源码 require 下由 Rust 组装，两个消费者与完整 model 一致」。
   不表示原始 EPRU/库 parser、ProjectModel、CBB、默认 Rust、auto、打包或真机完成。

## 8. 验收记录（2026-11-25）

- **实现与主代理复审**：新增 `core/designjson.py`、Rust `connectivity.rs`、model domain 分派和两份
  schema，owner=170。真实三锚点首跑即证明 model/run_review/generate_architecture 一致；复审又收紧
  work items 漏算 symbols、空 net、响应重复 designator/net name 三处，修正 stub 未先折叠组件和
  双板测试硬编码路径顺序两处测试问题。非 ASCII numeric（含 `²`）与容器属性值的 require 保守
  拒绝已写入合同，off 原行为不变。
- **主代理 Python 联合邻域**：621A/B/C/D1/D2/D3、182、epro2_model、architecture、038F4/F5/P/P1/W、
  88/88F、125/125b/127b/#85、126A/C、516、540c、owner/layer/doc/hygiene、017 →
  **1257 passed / 4 failed in 76.20s**。4 红仍为其他线 `test_540c_contracts` 的 CLI help/argparse
  漂移，本批未改 CLI，不称全绿。新批与 owner 聚焦 **68 passed / 0 skipped**；真实四例全部实跑。
- **Rust 主代理终验**：fmt、Clippy 零告警；`cargo test --workspace` **292 passed / 4 ignored /
  0 failed**（21 suite）。新 connectivity 19、CLI model 9（含 D2 旧 7）通过。旧 differential
  **17/17**，双侧 SHA-256 均为 `6643840603f19db157813802b18ecf8af359e7d5bf202cf70bfc87bba9e27833`。
- **两个真实消费者与基线**：ROBOT/LLC/第二公开板完整 DesignModel dataclass 相等，model SHA 分别
  `be8e59fd…`、`915d6a16…`、`ba1f81d4…`；Finding 9/0/55 与 architecture 152/0/268 slots 不变。
  architecture 哈希输入统一为 `markdown/section/intent_markdown`，对应 `cda57154…`、`f0f0ab16…`、
  `225e2a92…`，早期 camelCase 键只属探针口径差异。合成 eprj3 单/双板按 uuid 隔离，off==require。
- **进程与性能**：off 零进程；require 每次 `build_design_model` 一个 connectivity 批，另有一次
  既有 declarations 批，不伪称整次只有一个 model 进程。ROBOT connectivity 为 **992 work items /
  98045 bytes**；交替四轮去首对 median off **0.0283360s**、require **0.0904269s**，证据
  `.tmp_621d3/perf-connectivity.json`。完整模型组装仍有明显进程成本，默认 off。
- **主代理独立变异**：放行非空 duplicateDesignators → `1 failed`，恢复后 `1 passed`；负数脚序
  反转 → `1 failed`，恢复后 `1 passed`。均 `cp+SHA-256` 恢复且哈希相同。
- **边界**：未跑 Python 全量、未做真机/发布/exe/pip 打包或默认切换；未迁移原始 EPRU/库 parser、
  ProjectModel、CBB、KiCad、`.eprj2` 或在线模型。下一批 621D4 迁移原始 DEVICE/FOOTPRINT/SYMBOL
  库表投影，并评估与 connectivity 合批以降低本批实测的进程成本。
