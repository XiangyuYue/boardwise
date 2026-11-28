# 621D4 — 原始 PCB 库投影与 connectivity 合批

- 母计划：`tasks/621_review_rust_migration.md` §7；前置 621A/B/C/D1/D2/D3 已完成工作树聚焦验收。
- 状态：**D4A/D4B 实现与聚焦验收完成（工作树）；默认仍 off，未开放 auto，未跑全量**。
- 归属：shared 集成锁。只许 `off` / `require`，失败具名，不回退 Python。
- 非目标：不迁移 ZIP/folder 容器、行框、ticket/client 一致性视图、PcbContext 几何、原理图库模型、
  ProjectModel、CBB 或 livepath；不改 038L/M/N 的 first-wins 差分投影、Finding、规则判据和绘制线。

## 1. 裁决：一个 `pcb-design` 批，而不是三个串行批

621D3 仍有 `device_metas()`、`footprint_titles()`、`symbol_pin_names()` 三份 Python 库表。
若分别迁移再调 connectivity，require 会变成 declarations + library + connectivity 三进程。
本批直接定义 **`domain="pcb-design"`**：

```text
Python PcbContext + 原始 DEVICE/FOOTPRINT/SYMBOL Document.records + project_meta
  → boardwise-cli model / pcb-design（每 PCB document 一批）
  → canonical library {devices, footprints, symbols}
  → 同一进程内组装 canonical DesignModel
  → Python 同时校验 library 与 design，并保证二者使用同一份库表
```

D3 的 `pcb-connectivity` 合同继续可用，不改其 schema 或行为；D4 是新的显式 domain，不往 D3
塞可选原始文档字段。`build_design_model` 在 require 下仍是 declarations + design 两进程，
不会退化成三进程；直接调用公共库 API 时也复用同一 design 批并只取 library，不另开第二份实现。

两个真实消费面：

1. 公共 `device_metas()` / `footprint_titles()` / `symbol_pin_names()`：离线 off/require 全等，
   包含 attributes、空标题、Pin.name 与重复文档；
2. `build_design_model` 及其 `run_review` / `generate_architecture` 两消费者：完整 model 与报告输入不变。

## 2. 输入合同：`pcb-design-input-v1.schema.json`

root 为 `boardwise.canonical-model-input/1`、`domain="pcb-design"`，只有 `schema/domain/documents`。
document 只有 `queryId/identity/designInput`；identity 与 D2/D3 完全相同。

```json
{
  "schema": "boardwise.canonical-model-input/1",
  "domain": "pcb-design",
  "documents": [{
    "queryId": "pcb0",
    "identity": {"source": "public.epro2", "boardUuid": "pcb1",
                 "title": null, "editVersion": "4.1.94"},
    "designInput": {
      "project": {"title": "public"},
      "placements": [{"id": "c1", "designator": "R1", "footprint": "fp1",
                      "deviceId": "dev1", "attrs": {}}],
      "pads": [{"componentId": "c1", "pinNumber": "1", "net": "GND"}],
      "padNets": [],
      "libraryDocuments": [{
        "docType": "DEVICE", "uuid": "dev1",
        "records": [{"type": "META", "id": "META",
                     "body": {"title": "10k", "attributes": {"Symbol": "sym1"}}}]
      }]
    }
  }]
}
```

- `designInput` 只有 `project/placements/pads/padNets/libraryDocuments`。前三张表和 project 与 D3
  完全相同，顺序不得重排；pad/padNet 的 net=null 是读到的无网结果，空串拒绝。
- libraryDocument 只有 `docType/uuid/records`；docType 仅 `DEVICE/FOOTPRINT/SYMBOL`，uuid 为
  string|null。DEVICE/FOOTPRINT 只排斥 `None`（空串仍是合法键），SYMBOL 的 `if not uuid`
  同时排斥空串与 None。
- record 只有 `type/id/body`：id 为 string|null，body 必须为 object。Python 投影时去掉 DOCHEAD
  和 body=None 的记录，文档本身即使剩零 records 也保留。原始字段和 attrs/attributes/project 内业务键不改写。
- documents 是 source 中的库文档顺序；records 是文档内顺序。不要把 source.documents_of_type
  三趟调用拼成交替类型顺序，输入直接遍历 source.documents 并保留这三类。
- 上限：4096 documents、262144 work items、64 MiB、60 s。work items =
  placements + pads + padNets + 所有 libraryDocument.records；Python/Rust 均在读取语义前计算。
  空 documents 零进程；有 designInput 但零 placements/records 仍返回答案。

## 3. 原始库语义（PCB 侧，不是 038L/M/N）

### DEVICE：`device_metas`

- 遍历 DEVICE 文档的每条 META，**last-META / last-document wins**，与 Python dict 赋值相同；
  首次位置保留，值取最后。038M 的 first-META/first-wins 不得混入。
- title = `str(body.get("title") or "")`，**不 strip**；`"null"` 标题原样保留，空标题也占位。
- attributes：None → `{}`；object 原样携带；其他类型按 `optional_object` 具名拒绝。
  body 已是 canonical object，不另做第二套网表解析。
- 输出 devices 为 uuid → `{title,attributes}`；Python 用 map key 重建 `DeviceMeta.uuid`。

### FOOTPRINT：`footprint_titles`

- 每条 META 同样 last-META / last-document wins；title 的读法与 DEVICE 相同，不 trim、不排除 "null"。
- 输出 footprints 为 uuid → title；空标题不会挡住后来的 META，因为本读法本来就是 last-wins。

### SYMBOL：`symbol_pin_names`

每个 SYMBOL 文档独立两阶段，uuid falsy 整份跳过：

1. 先收集全部 PIN 为 `[number,name]` 空对，并按 `str(record.id)`（id 非空时）和 `e<zIndex>`
   两种键 `setdefault` 索引；indexed 保留每个 PIN 的文件序。
2. 再按文件序读 PIN/ATTR：PIN 用 `str(record.id or "")` 优先、`e<zIndex>` 回退设置 open_slot；
   ATTR 只读 Pin Number/Pin Name，value=`str(body.value or "").strip()`，空串和小写 `"null"` 跳过；
   parentId 命中 slots 时只用该 slot，未命中才用 open_slot；每个字段 first-writer-wins，
   **parentId 命中但字段已写时不得再退回 open_slot**。
3. table = `{number: name for number, name in indexed if number and name}`；重复 number 后值覆盖、
   首次位置保留；Pin Type 和其他 ATTR 不读。table 非空才写 `names[uuid]=table`，重复 uuid 的
   后一个非空 table 覆盖先前者，空 table 不清空已有结果。

标题/ATTR 的标量 str 采用 Python 等价拼写；容器值的 repr 不在本切片支持，require 具名拒绝，
off 保持原行为，不静默换成 JSON 拼写。

## 4. 输出合同：`pcb-design-v1.schema.json`

root 为 `boardwise.canonical-model/1`、`domain="pcb-design"`，只有 `schema/domain/results`；result 只有
`queryId/identity/library/design`，identity 与请求逐字段相同。

- `library` 只有 `devices/footprints/symbols`，形状见 §3；这是公共库 API 的 canonical 读数。
- `design` 与 D3 `pcb-connectivity` 的 DesignModel 完全一致：components、pins、nets、raw、
  五个空 provenance 字段和 `pinWires:null`。组装时只能使用本结果 library，不能让第二份 Python
  库表混入，否则公共 API 与 model 会各读一套事实。
- Python `core/libraryjson.py` 先严格校验 library，再用其构造 D3 Connectivity，并调用
  `designjson` 的公开单结果解码入口完成 DesignModel 校验。不得复制第二套 design 校验器。
- 响应重复 component designator/net name、空 net、非空 provenance、role/block 非 null、
  project 被改写都具名拒绝。

## 5. Python 接入与进程纪律

新增 shared `core/libraryjson.py`（owner 170→171），复用 `modeljson.Identity`、D3 输入 dataclass、
`designjson` 解码与 `core.reviewmath.run_document`，不另造 runner/mode/env。

`parsers/epro2_model.py`：

- `off` 的三个公共库函数与 build_design_model 保持原实现，零 Rust 进程；
- `require` 的 build_design_model 仍先读同一 PcbContext，再把原始库文档与 context 合成一个
  pcb-design 批，直接取返回 model；无 PCB document 时继续原 empty model + raw.project，零进程；
- `require` 直接调用三个公共库 API 时也走同一 pcb-design 投影并只取对应 library；无 PCB 的
  空 context 可以参与，不能因为 design 为空就丢库；
- 缺二进制、超时、非零、stderr、坏 JSON、错 schema/domain/queryId/identity/project/library/design
  都具名失败，不回退 Python。旧公开函数签名与 monkeypatch 面不变。

`designjson` 只允许新增一个**公开单结果解码入口**，复用现有 `_designs_of` 的内部逻辑；
D3 行为与负例不得因此改变。

## 6. 冻结公开基线

library 哈希口径：`devices` 的 DeviceMeta dataclass + footprints + symbols，`sort_keys=True`、
紧凑 UTF-8、`allow_nan=False`。DesignModel 与 architecture 哈希沿用 D3 §5。

| 公开样本 | 原始库输入 | library SHA-256 |
|---|---|---|
| ROBOT | 160 library documents；5654 non-null rows = **5494 canonical records + 160 DOCHEAD**；60 devices / 40 footprints / 59 symbols / 330 names | `021d34fe8416a0c135460216c98059e766be7a67cad759cf15c88f6b0e891d71` |
| LLC | 245；8542 = **8297 + 245**；81 / 81 / 79 / 263 | `ab1f3c2800a069a48891d285279d40010e2e84bda2e728120b52d6f047022cd4` |
| 第二公开板 | 282；8905 = **8623 + 282**；110 / 68 / 102 / 475 | `733ef55db3a015f1f3b1a8fc0497c0054ba74fc17397edf4ff06d753298b1756` |

ROBOT pcb-design work items = 49 placements + 221 pads + 233 padNets + **5494 canonical library records**（已去 DOCHEAD）= **5997**。
LLC/第二公开板同口径分别为 8579 / 9723；表格保留 non-null 原始行数是为了说明 DOCHEAD 不计入合同，
不得再把 5654 直接当作 work items。
三个样本的 model/Finding/architecture 基线继续使用 D3 §5，不重造一套数字。

## 7. 验收矩阵与 negative control

| 维度 | 本批覆盖 | 必须不变 / 不得声称 |
|---|---|---|
| V3 / `.epro2` | ROBOT、LLC、第二公开板 library + model + 两消费者 | 不声称 V3 真机或容器/行框迁移 |
| V4 / `.eprj3` | 合成库文档、单/双板、同内容库副本；038P1 分歧库仍拒绝 | 不声称真实 V4 多板/CBB；重复 PCB 不双审、分歧库不串板 |
| `.eprj2` | 未覆盖，旧边界不动 | 不外推 |
| 在线 / 离线 | 仅离线 | 不声称 connector/宿主库一致 |
| 普通器件 / CBB | 普通库文档 | CBB 未展开，空 provenance 不代表块内部已证明 |
| 旧 038L/M/N | PCB last-wins 新域单独测试 | 旧 first-wins 差分与 17 case 一字不变 |

negative control：off 零进程；无 PCB build 零进程；公共库空标题/last-META/双 pin 键/空 table 语义不翻；
D2/D3 domain 不变；原始 stats 不被库读取改动；D4 不允许 declarations + library + connectivity 三进程。

## 8. 实施与验收

1. 新 `core/libraryjson.py`、Rust `pcb_design.rs` 与 model 分派、两份 schema、
   `tests/test_621d4_pcb_design_library.py`；`epro2_model.py` 只加原始文档投影与 require 分支。
2. 聚焦：新批、epro2_model、architecture/review、038F4/F5/P/P1、038L/M/N/T、621A/B/C/D1/D2/D3、
   540c、owner/layer/doc/hygiene；不默认全量。Rust fmt/Clippy/workspace test。
3. 合成负例：last-META、重复 uuid、空标题、attributes shape、V3 双 pin 键、parentId 已写不得回退、
   重复 number、空 table、Pin Type、错 library/design/provenance/identity、超 work items/bytes、超时非零。
4. 主代理至少两项变异先红后 cp+SHA 恢复：建议 last-META 改 first、pin parentId 错回退、
   空 table 清旧值、off 误走 Rust、design 用了另一份库表。
5. 性能：ROBOT build_design_model off/require 交替四轮去首对，记录 median、domain 次数、work items
   和请求字节；与 D3 的 off 0.0283360s / require 0.0904269s 同机比较，不预设加速。
6. 完成只表示「原始 PCB 库表与 DesignModel 在 require 下由同一 Rust 批生成，公共库 API 与两个
   消费者一致」。不表示容器/完整 EPRU parser、ProjectModel、CBB、默认 Rust、auto、打包或真机完成。

## 9. 验收记录（2026-11-25）

- **实现与主代理复审**：新增 `core/libraryjson.py`、Rust `pcb_design.rs`、model 分派和两份 schema，
  owner=171。D3 `designjson.decode_result` 成为唯一 design 校验入口。复审修正 uuid=None/SYMBOL 空串
  被 Python 预检误拒的问题，输入现在与 schema/Rust 一样原样转发，由后端按旧规则跳过；D3 六条生产
  集成夹具改认 `pcb-design`，D3 direct `pcb-connectivity` 及全部负例仍保留。work items 统一扣除
  DOCHEAD，ROBOT 为 5997，不是原始 non-null 行数 6157。
- **主代理 Python 联合邻域首轮**：621A/B/C/D1–D4、182、epro2_model、architecture、131a、038F/L/M/N/
  P/T/W、88/88F、125/125b/127b/#85、126A/C、516、540c、owner/layer/doc/hygiene、017 →
  **1525 passed / 12 failed in 85.34s**。4 红为其他线 CLI 漂移，另 8 红是 621A 后未同步的 038L/M/N/T
  计数钉。随后四个文件改到合法 11/17（含 038T 的 13:15 与 15:17 精确切片）→ **78 passed**；
  D4+D3 合并 **111 passed / 0 skipped**，真实三锚点及合成 V4 均实跑。全部修正后的同范围联合复跑为
  **1533 passed / 4 failed in 60.63s**，剩余 4 红仍仅是上述其他线 CLI 合同漂移。
- **Rust 主代理终验**：首轮完整测试复现既有 `review_math_sample` 共用临时目录竞态（cases.json EOF），
  改为 pid+原子序号唯一目录后，默认并行 workspace 两轮均 **315 passed / 4 ignored / 0 failed**。
  fmt/Clippy 零告警；新 pcb_design 21、CLI model 11（D2/D3 旧例保留）通过。该修正只隔离测试文件，
  不改生产算法。
- **公共库与两个消费者**：ROBOT/LLC/第二公开板 library SHA 分别 `021d34fe…`、`ab1f3c28…`、
  `733ef55d…`，model/Finding/architecture 与 D3 基线完全一致；公共 device_metas/footprint_titles/
  symbol_pin_names 与 build_design_model 使用同一答案。合成 eprj3 单/双板和同内容库副本通过，
  038P1 的重复 PCB/分歧库拒绝未改。旧 Python/Rust differential **17/17**，SHA 仍为
  `6643840603f19db157813802b18ecf8af359e7d5bf202cf70bfc87bba9e27833`。
- **进程与性能**：off 零进程；require 每 build 为 declarations + pcb-design 两批，未退化为三批。
  ROBOT **5997 work items / 1,573,478 bytes**；交替四轮去首对 median off **0.0261516s**、require
  **0.2669219s**，证据 `.tmp_621d4/perf-pcb-design.json`。相比 D3 的 0.0283360/0.0904269s，
  合批虽减少进程数，原始 JSON records 传输反而成为主成本，默认 off。
- **主代理独立变异**：空 SYMBOL table 清掉先前 uuid → `1 failed`，恢复后 `1 passed`；
  `design_of_library` 改传空 DEVICE 表 → `1 failed`，恢复后 `1 passed`。均 `cp+SHA-256` 恢复且哈希
  相同。另一次 Python 侧把 answered.devices 改空未形成反例（design 校验只消费后端 model），已恢复且
  不计入有效变异，随后改在真正的 Rust 合装点验证。
- **边界**：未跑 Python 全量、未做真机/发布/exe/pip 打包或默认切换；未迁移容器/行框、ProjectModel、
  CBB、KiCad、`.eprj2` 或在线模型。下一批 621D5 优化原始库文档传输并复用 Rust EPRU 行框，
  目标是减少本批实测的大 JSON 成本，不借合批宣称完整 parser 或默认 Rust。
