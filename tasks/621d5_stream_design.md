# 621D5 — surviving EPRU 原文切片与 pcb-design 合批

- 母计划：`tasks/621_review_rust_migration.md` §7；前置 621A/B/C/D1–D4 已完成工作树聚焦验收。
- 状态：**D5 技术评估完成：生产采用语义过滤后的 canonical；stream 仅保留显式差分 API，不默认采用**。默认仍 off，未开放 auto，未跑全量。
- 归属：shared 集成锁。只许 `off` / `require`，失败具名，不回退 Python。
- 非目标：不在 Rust 重做 ticket/client 一致性裁决，不迁移 ZIP/folder 容器、PcbContext 几何、
  ProjectModel、CBB 或 livepath；不改 last-META、双 pin 键、DesignModel、Finding 或绘制线。

## 1. 问题与裁决

621D4 的 canonical record JSON 语义正确，但 ROBOT require 0.267s 的主要成本是 Python 逐记录构造
`{type,id,body}`、JSON 编码和 Rust 再建对象。完整原始流又含整板 2.82MB，且 V4 多文件会重置
`EpruRecord.line_no`，不能直接发送后让 Rust 再裁决。

本批新增 **`domain="pcb-design-stream"`**：Python 只把**一致性视图已经存活的记录原文**切片，
Rust 用既有 EPRU 行框解析这些片段，然后复用 D4 的 `library_of + design_of_library`。

```text
Python consistent Document.records + 原始文本块
  → 每个 library document 的 surviving record lines（不重序列化 body）
  → pcb-design-stream（每 PCB document 一批）
  → 与 D4 完全相同的 library + DesignModel
```

**一致性不由 Rust 二次决定。** 每个输入 library document 的 `docType/uuid/text` 都来自同一份
consistent `Document`；`text` 只含该 Document.records 中 `type != DOCHEAD && body != None` 的原始行。
Rust 不读 DOCHEAD、不比较 ticket/client、不选择版本，因此不会改变 038U/U2 或 038P1 的读法。

D4 `pcb-design` 与 D3 `pcb-connectivity` 继续保留。性能实测推翻「真实 loader 应优先 D5」的
初始假设：过滤后 stream 仍明显慢于 canonical，故**生产固定 D4 canonical**，D5 仅作为
`libraryjson.build_stream` 的显式差分/实验 API。无原始文本的手工 source 同样走 D4，不新增
环境变量或第三套默认模式。

## 2. raw_text 载体（只读、不得改旧相等性）

`Epro2Source` 增加不参与 `repr/eq` 的原始文本块与 document→chunk 映射：

- `.epro2`：一个 chunk，全部 document 默认映射到 0；
- `.eprj3`：每个 `pcb/**/*.epcb2` 一个 chunk，`raw_origins[id(document)]` 指向其真实文件；
  不拼接后使用行号，避免第二块板从 line 0 重数；
- 手工 source 缺省 `raw_chunks=()`，`raw_stream(document)` 返回 None，走 D4；
- 这些字段只用于把 record.line_no 对回原文，不能进入 DesignModel.raw、报告或 BoardGeometry 比较。

取文本片段时必须用 `record.line_no` 索引**该 document 自己的 chunk**，而不是全局拼接文本。
不得通过重新 `json.dumps(record.body)` 制造原文，否则又复制一份高成本读法并改变浮点/键序。

## 3. 输入合同：`pcb-design-stream-input-v1.schema.json`

root 为 `boardwise.canonical-model-input/1`、`domain="pcb-design-stream"`，只有
`schema/domain/documents`。document 只有 `queryId/identity/designInput`，identity 与 D2–D4 相同。

`designInput` 只有 `project/placements/pads/padNets/libraryDocuments`；前三表与 project 同 D4。
libraryDocument 只有：

- `docType`：DEVICE / FOOTPRINT / SYMBOL；
- `uuid`：string|null，跳过规则与 D4 相同（DEVICE/FOOTPRINT 跳 None，SYMBOL 跳 falsy）；
- `text`：一份 EPRU record-line fragment，允许空串。每行来自同一 source document 的 surviving
  record，保持文件顺序；**不含 DOCHEAD、不含 body=None 记录、不需要完整文档边界**。

示例：

```json
{
  "schema": "boardwise.canonical-model-input/1",
  "domain": "pcb-design-stream",
  "documents": [{
    "queryId": "pcb0",
    "identity": {"source": "public.epro2", "boardUuid": "pcb1",
                 "title": null, "editVersion": "4.1.94"},
    "designInput": {
      "project": {"title": "public"},
      "placements": [], "pads": [], "padNets": [],
      "libraryDocuments": [{
        "docType": "DEVICE", "uuid": "dev1",
        "text": "{\"type\":\"META\",\"id\":\"META\"}||{\"title\":\"10k\",\"attributes\":{}}|"
      }]
    }
  }]
}
```

- 上限：4096 documents、262144 work items、64 MiB、60 s。work items =
  placements + pads + padNets + 所有 fragment 的非空记录行数。Python/Rust 均在语义读取前计算。
- 空 documents 零进程；空 fragment 保留该文档但不产库行。fragment 中的 malformed 记录、非 object body、
  非 string id 都具名拒绝，不能当空行或有效记录。
- raw text 可以带 V3 终止行、V4 EOF 空 body 变体，但 Python 已把空 body 记录排除；
  Rust 不借这些变体添加、删除或修复记录。

## 4. 输出合同：`pcb-design-stream-v1.schema.json`

除 root `domain="pcb-design-stream"` 外，与 D4 `pcb-design-v1` 完全相同：
`queryId/identity/library/design`，library 为 devices/footprints/symbols，design 为完整 DesignModel。
D4 的 last-META/last-document、title 不 trim、attributes shape、SYMBOL 两阶段、空 table、
props/值/封装回退、Pin 分组/排序、位号折叠和反向构网全部复用生产实现，不能复制第二套算法。

Python `core/libraryjson.py` 参数化 domain 后复用同一 `_libraries_of` 响应校验，不另写
library/design 解码器。D4 canonical 的响应 domain 仍严格是 `pcb-design`，D5 是 `pcb-design-stream`。

## 5. Python 接入与回退

`core/libraryjson.py` 增加 StreamDocument/StreamQuery 与 `build_stream()`：

- 复用 `modeljson.Identity`、D3 Connectivity、D4 response decoder 和 `core.reviewmath.run_document`；
- work items、queryId、identity、schema、结果顺序和错误语义与 D4 一致；
- 不新增环境变量、runner 或第三套 design 校验。

`parsers/epro2_model.py`：

- `off` 完全保持旧路径，零 Rust 进程；
- **生产 `_one_batch` 无条件走 D4 canonical**，公共库 API 与 build_design_model 不因为 raw chunks
  存在就改走 stream；只有显式调用 `libraryjson.build_stream` 才使用 D5；
- 缺 raw chunk 的手工 source 同样走 D4 canonical，现有合成测试与调用方不被强行拒绝；
- 无 PCB document 的 build 继续 empty model + raw.project，零进程；直接公共库 API 可用空 context
  参与 D4，不丢库；
- 旧 D3/D4 stub 通过 `raw_stream(document)=None` 固定 canonical 回退；D5 测试以 test-local helper
  显式构造 stream，证明 alternative 的输出等价，不把实验 API 写成默认路径。

## 6. 基线、语义过滤与性能裁决

ROBOT surviving library 原文切片为 1,570,267 bytes / 5494 records，D4 canonical request 为
1,573,478 bytes，原文流没有带宽级收益。进一步按库读者的真实消费集合过滤：

- DEVICE / FOOTPRINT 只传 META，SYMBOL 只传 PIN / ATTR；DOCHEAD、body=None 和其余图形/文本记录不传；
- 这些被裁记录本来就不会被库函数读取，off 仍走整份文档，canonical 与 stream 的 library/model 不变；
- ROBOT 从 5494 降至 **1563 records（裁掉 3931，72%）**，work items 从 5997 降至 **2066**；
  LLC 为 1521 / 1803，第二公开板为 2339 / 3439。

| 路径（ROBOT，交替四轮去首对 median） | 读数 | 裁决 |
|---|---:|---|
| D4 原始 canonical（5997 items / 1,573,478 bytes） | require 0.2669219s | 初始基线 |
| D5 未过滤原文流 | require 0.6025164s | 明显更慢，不采用 |
| D5 语义过滤（2066 items / fragment 601162 bytes / request 754950 bytes） | require 0.5274181s | 仍更慢，不采用 |
| D4 语义过滤（2066 items / request 643016 bytes） | require **0.1668495s**，off 0.0320180s | **生产采用** |

library、DesignModel、Finding、architecture 的哈希继续用 D3/D4 基线。D5 只证明原文流的输出
等价与行框可行性，不构成默认切换；性能证据为 `.tmp_621d5/perf-stream-design.json` 与
`.tmp_621d5/perf-canonical-filtered.json`。

## 7. 验收矩阵与 negative control

| 维度 | 本批覆盖 | 必须不变 / 不得声称 |
|---|---|---|
| V3 / `.epro2` | ROBOT、LLC、第二公开板 library + model + 两消费者，D4/D5 双传输 | 不声称 V3 真机或一致性视图已 Rust 化 |
| V4 / `.eprj3` | 合成单/双板与多 chunk 同 line_no，库副本 guard 不变 | 不声称真实 V4 多板/CBB；重复 PCB 不双审、分歧库不串板 |
| `.eprj2` | 未覆盖，旧边界不动 | 不外推 |
| 在线 / 离线 | 仅离线 | 不声称 connector/宿主库一致 |
| 普通器件 / CBB | 普通库文档 | CBB 未展开，空 provenance 不代表块内部已证明 |
| canonical 回退 | 手工 source 无 raw chunk 继续 D4 | 不得把回退写成自动切换默认或 auto 模式 |

negative control：off 零进程；无 PCB build 零进程；raw text 不包含被淘汰版本、DOCHEAD 或空 body；
D2/D3/D4 domain 不变；D5 不重新裁决 ticket/client；library/model/Finding/architecture 全等。

## 8. 实施与验收

1. `Epro2Source` raw chunks/origins、`core/libraryjson.py` stream 适配、Rust `pcb_design_stream.rs`、
   两份 schema、`tests/test_621d5_stream_design.py`；D4 `pcb_design` 只暴露必要的合装辅助入口。
2. 聚焦：新批、epro2_model、architecture/review、038F4/F5/P/P1/U/U2、038L/M/N/T、621A/B/C/D1–D4、
   540c、owner/layer/doc/hygiene；不默认全量。Rust fmt/Clippy/workspace test。
3. 合成负例：被淘汰版本原文不得混入、V3/V4 EOF、同 line_no 多 chunk、malformed/错 body/id、
   空 fragment、错 domain/queryId/identity/project、超 work items/bytes、超时非零、canonical 回退。
4. 主代理至少两项变异先红后 cp+SHA 恢复：建议混入被淘汰记录、chunk 映射错、重复/缺失行、
   off 误走 stream、stream 与 canonical 输出分叉。
5. 性能：ROBOT build_design_model off/require 交替四轮去首对，记录 median、domain、work items、
   原始片段与 JSON 实际字节；与 D4 同机值比较，不预设加速。
6. 完成只表示「surviving EPRU 原文片段在 require 下由 Rust 解析并与 D4 输出一致」。不表示
   一致性裁决、容器、ProjectModel、CBB、默认 Rust、auto、打包或真机完成。

## 9. 验收记录（2026-11-25）

- **实现与主代理复审**：新增 `pcb-design-stream`、`core/libraryjson.py` 的显式 stream API、Rust
  `pcb_design_stream.rs` 和两份 schema；`Epro2Source` raw chunks/origins 不参与 repr/eq。复审修正
  跨块库集合被 target chunk 缩窄的问题，D4/D5 现在遍历同一 source 库集合并各用自己的 chunk；
  DOCHEAD 具名拒绝，删除「补行不会改变答案」的错误承诺。D4 提取 `document_header` 以避免第二套
  identity 校验，D4 normalized 合装入口供 D5 复用。
- **语义过滤与生产裁决**：共享 `_carried_record` 只传 DEVICE/FOOTPRINT META 与 SYMBOL PIN/ATTR，
  两个传输的记录集合相同，off 仍读整份文档。ROBOT 从 5997 降至 2066 work items，D4 request 从
  1,573,478 降至 643016 bytes。实测过滤后 stream 仍 0.5274181s，canonical 0.1668495s，故生产
  `_one_batch` 无条件 canonical；`libraryjson.build_stream` 只作显式差分/实验 API，无新 env。
- **主代理 Python 联合邻域**：621A/B/C/D1–D5、182、epro2_model、architecture、131a、038F/L/M/N/
  P/T/U/U2/W、88/88F、125/125b/127b/#85、126A/C、516、540c、owner/layer/doc/hygiene、017 →
  **1664 passed / 4 failed in 85.31s**。4 红仍为其他线 `test_540c_contracts` 的 CLI help/argparse
  漂移，本批未改 CLI，不称全绿。D5+D4+D3 聚焦 **154 passed / 0 skipped**；真实三板 canonical
  与显式 stream 均 off==require，domain 证据分开。
- **Rust 主代理终验**：fmt、Clippy 零告警；`cargo test --workspace` **337 passed / 4 ignored /
  0 failed**（23 suite）。新 stream 16、CLI model 13（D2/D3/D4 旧例保留）通过。旧 differential
  **17/17**，双侧 SHA-256 均为 `6643840603f19db157813802b18ecf8af359e7d5bf202cf70bfc87bba9e27833`。
- **主代理独立变异**：`_carried_record` 失效让 POLY/PAD/RECT 重新入批 → `1 failed`，恢复后
  `1 passed`；放行 DOCHEAD → `1 failed`，恢复后 `1 passed`。均 `cp+SHA-256` 恢复且哈希相同。
- **边界**：未跑 Python 全量、未做真机/发布/exe/pip 打包或默认切换；未迁移一致性裁决、容器、
  ProjectModel、CBB、KiCad、`.eprj2` 或在线模型。stream 是完成评估但未采用的备选传输，不写成
  优化成功或生产默认。下一批 621D6 合并 declarations+design 为单板一批，继续降低进程成本。
