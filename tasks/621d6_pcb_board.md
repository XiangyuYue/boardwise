# 621D6 — declarations + pcb-design 单板合批

- 母计划：`tasks/621_review_rust_migration.md` §7；前置 621A/B/C/D1–D5 已完成/评估完成。
- 状态：**D6A/D6B 实现与聚焦验收完成（工作树）；默认仍 off，未开放 auto，未跑全量**。
- 归属：shared 集成锁。只许 `off` / `require`，失败具名，不回退 Python。
- 非目标：不改变一致性视图、PcbContext 几何、库/模型语义、Finding 或绘制线；不做 auto、打包或真机。

## 1. 目标不是换 domain，而是少一个进程

621D5 后，`build_design_model` 在 require 下仍先由 `collect_pcb_context` 起 declarations 批，
再由 `_one_batch` 起 pcb-design 批。若只把两个 JSON 拼到一个新 domain 而不改调用顺序，
第二个批仍会拿到 D2 已填好的 context，进程数不会下降。

本批新增 **`domain="pcb-board"`**，一次返回 `declarations + library + design`：

```text
source.pcb_context(defer_declarations=True)
  → Python 仅做几何/焊盘/器件上下文，声明三表暂缓
  → pcb-board（D2 declaration records + D4 designInput）
  → declarations → 回填同一个 PcbContext
  → library + DesignModel（同一批、同一事实源）
```

- 新鲜 source 的 `build_design_model` 必须从 **2 进程降为 1 进程**；
- 后续 `build_board_geometry(source)` 读取同一 context，不再起 declarations 批；
- 若调用方先建了带 declarations 的 context，则允许复用，不承诺绝对只有一次，但不得多读一次
  Python declaration 分支或重复起 D2；
- 公共 `device_metas` / `footprint_titles` / `symbol_pin_names` 也走 pcb-board 并只取 library，
  无 PCB 时 declarations 为空，库不得丢。

D2/D3/D4/D5 的 domain 与直接 API 继续保留；生产 `build_design_model` 与公共库 API 使用 D6。
D5 原文流仍只是显式实验 API。

## 2. 输入合同：`pcb-board-input-v1.schema.json`

root 为 `boardwise.canonical-model-input/1`、`domain="pcb-board"`，只有 `schema/domain/documents`。
document 只有 `queryId/identity/declarations/designInput`：

- identity 与 D2–D5 相同；
- `declarations` 是 D2 的 declaration records 数组（`kind/key/body`）；
- `designInput` 是 D4 的 `project/placements/pads/padNets/libraryDocuments`，library record 为
  `{type,id,body}`，继续采用 D5 的语义过滤（DEVICE/FOOTPRINT 只 META、SYMBOL 只 PIN/ATTR）。

work items = D2 records + placements + pads + padNets + library records。上限仍为
4096 documents / 262144 work items / 64 MiB / 60 s。空 documents 零进程；空 declarations 合法，
公共库 API 或无 PCB 时仍返回空 declarations + 实际 library/design。

queryId 唯一，identity/project 原样回接；D2/D4 的封闭字段、null、类型与负例全部保留。

## 3. 输出合同：`pcb-board-v1.schema.json`

root 为 `boardwise.canonical-model/1`、`domain="pcb-board"`，只有 `schema/domain/results`；
result 只有 `queryId/identity/declarations/library/design`：

- `declarations`：D2 的 `layers/stackup/netMeta`；
- `library`：D4 的 `devices/footprints/symbols`；
- `design`：D3/D4 的完整 DesignModel 与空 provenance。

Rust 必须复用：
1. D2 `model` 的 declaration normalized 投影；
2. D4 `pcb_design::normalized` 的 library+design 合装；
3. D4 `document_header` 的 identity/designInput 校验。

不得复制第三套 declaration、library 或 design 算法。

Python 新增 shared `core/boardjson.py`（owner 171→172）：

- `modeljson` 新增公开单结果 declaration decode；D2 批读取复用它；
- `libraryjson` 新增公开单结果 library+design decode；D4/D5 批读取复用它；
- `boardjson` 只编排这三份既有校验并返回 `Board(declarations, Library)`，不得再写一套模型校验。

## 4. 延迟声明与回填纪律

`collect_pcb_context(..., defer_declarations=False)` 与 `Epro2Source.pcb_context(defer_declarations=False)`
增加**仅内部使用**的可选延迟参数：

- 缺省 False，D2 的 off/require 行为完全不变；
- True 时，不执行 D2 Rust 批，也不执行 Python 的 LAYER/LAYER_PHYS/NET 三个声明分支；
  其余 pad/track/via/pour/silk/placement/PAD_NET 全部照常；
- `build_design_model` 在 require 下用 deferred context 调 pcb-board，并把回答的 declarations 回填到
  **同一个** `context.layers/stackup/net_meta`；随后缓存中的 context 与 BoardGeometry 继续共用；
- 回填前不得让另一个消费者读到半成品 context。回填必须发生在 build_design_model 返回前；
- 如果 context 已存在，保持其身份和其余几何不变，只替换三声明表为 D6 读数；
- 无 PCB 时 build 继续 empty model + raw.project，零进程。

D6 不允许「deferred context + 另一个 declarations 批」：一旦走 D6，就不得再调用 D2
`modeljson.declare`。off 不允许 deferred，避免 Python 默认路径被改变。

## 5. 基线与两个真实消费者

ROBOT 当前生产基线：49 components / 46 nets / 231 pins，62 layers / 13 stackup / 46 netMeta，
library/model/Finding/architecture 哈希沿用 D3–D5；语义过滤后 D4 canonical 为 2066 work items、
D2 为 121 declaration records，D6 合计 **2187 work items**（库传输记录不重复计）。

两个真实消费者：

1. `build_design_model` + `build_board_geometry`：完整 DesignModel、BoardGeometry、声明三表一致；
2. `run_review` / `generate_architecture` 与 `identify_diff_pairs` / `read_stackup`：模型和声明消费不变。

D5 最终生产读数：off 0.0320180s、require 0.1668495s（2 进程）。D6 必须同机同流程比较，
目标是 1 进程且不牺牲任何等价性，不预设加速。

## 6. 验收矩阵与 negative control

| 维度 | 本批覆盖 | 必须不变 / 不得声称 |
|---|---|---|
| V3 / `.epro2` | ROBOT、LLC、第二公开板 declarations+library+model+geometry+两消费者 | 不声称 V3 真机或一致性裁决迁移 |
| V4 / `.eprj3` | 合成单/双板与多 chunk，逐板 context 与库身份不串 | 重复 PCB 不双审、分歧库不串板仍由 038P1 拒绝 |
| `.eprj2` | 未覆盖，旧边界不动 | 不外推 |
| 在线 / 离线 | 仅离线 | 不声称 connector/宿主模型一致 |
| 普通器件 / CBB | 普通库文档 | CBB 未展开，空 provenance 不代表块内部已证明 |
| 直接旧 API | D2 declarations、D3 connectivity、D4 canonical、D5 explicit stream 均保留 | 不得把 D6 当成旧 domain 改名或删除旧合同 |

negative control：off 零进程；无 PCB build 零进程；deferred 时 D2 不启动；D6 每 build 一次；
后续 geometry 不再起 declarations 批；D2/D3/D4/D5 输出与直接 API 全等；D6 不引入第二份模型。

## 7. 实施与验收

1. 新 `core/boardjson.py`、Rust `pcb_board.rs` 与 model 分派、两份 schema、
   `tests/test_621d6_pcb_board.py`；`epru.py`/`epro2_model.py` 只做 deferred 与 D6 接线。
2. 聚焦：新批、epro2_model、epru_parser、architecture/highspeed、038F4/F5/P/P1/U/U2、621A/B/C/D1–D5、
   540c、owner/layer/doc/hygiene；不默认全量。Rust fmt/Clippy/workspace test。
3. 合成负例：空 declarations、declarations 与 design 身份不一致、错 declaration 类型/顺序、
   错 library/design/provenance/project、超 work items/bytes、超时非零；deferred 的几何不丢。
4. 主代理至少两项变异先红后 cp+SHA 恢复：建议 deferred 仍起 D2、漏回填 declarations、
   D6 使用不同 identity/library、off 被 deferred。
5. 性能：ROBOT build_design_model off/require 交替四轮去首对，记录 median、进程 domain 与 work items；
   与 D5 的 0.1668495s 比较，不预设加速。
6. 完成只表示「declarations+library+DesignModel 在 require 下由同一 Rust 批生成，声明回填后
   两个消费者一致且进程从 2 降为 1」。不表示完整 parser、ProjectModel、CBB、auto、打包或真机完成。

## 8. 验收记录（2026-11-25）

- **实现与主代理复审**：新增 `core/boardjson.py`、Rust `pcb_board.rs`、model 分派和两份 schema，
  owner=172。D2 `declarations_of` 与 D4 `normalized/document_header` 复用；D2/D4 单结果 decoders
  复用，boardjson 不复制模型校验。deferred 仅缓三表，pads 铜层只补读一次、stats 不重复，
  合成 eprj3 双板各自一批。主代理另修复 require 失败后 off 误起 Rust 的恢复缺口：off 现具名
  `DeferredDeclarationsError`，不返回半成品；require 的 D2 恢复仍保留。合同 JSON 换行已规范为 LF。
- **主代理 Python 联合邻域**：621A/B/C/D1–D6、182、epro2_model、architecture、131a、038F/L/M/N/
  P/T/U/U2/W、88/88F、125/125b/127b/#85、126A/C、516、540c、owner/layer/doc/hygiene、017 →
  **1702 passed / 4 failed in 50.54s**。4 红仍为其他线 `test_540c_contracts` 的 CLI help/argparse
  漂移，本批未改 CLI，不称全绿。D6 全量 **38 passed / 0 skipped**；D6+D2–D5 聚焦 247 passed。
- **Rust 主代理终验**：fmt、Clippy 零告警；`cargo test --workspace` **355 passed / 4 ignored /
  0 failed**（24 suite）。新 pcb_board 16、CLI model 15（D2–D5 旧例保留）通过。旧 differential
  **17/17**，双侧 SHA-256 均为 `6643840603f19db157813802b18ecf8af359e7d5bf202cf70bfc87bba9e27833`。
- **两个真实消费者与基线**：ROBOT/LLC/第二公开板 declarations+library+model+BoardGeometry+
  run_review/generate_architecture+identify_diff_pairs/read_stackup 全部 off==require。新鲜 build
  **1 个 pcb-board 进程**，后续 `build_board_geometry` 零新增进程；model/Finding/architecture 与
  D3–D5 哈希不变，D2 declarations 与 D4 library 与直接 API 全等。
- **进程与性能**：ROBOT **2187 work items / 667213 bytes**，build+geometry 交替四轮去首对 median
  off **0.0303347s**、require **0.1493572s**；D5 同流程为 0.0320180/0.1668495s。证据
  `.tmp_621d6/perf-pcb-board.json`。进程由 2 降为 1 且时间下降，但 require 仍明显慢于 off，默认 off。
- **主代理独立变异**：deferred 误起 D2 → `1 failed`，恢复后 `1 passed`；`_read_copper_layers`
  失效 → 三板各 `1 failed`，恢复后三板 `3 passed`。均 `cp+SHA-256` 恢复且哈希相同。
- **边界**：未跑 Python 全量、未做真机/发布/exe/pip 打包或默认切换；未迁移一致性裁决、容器、
  ProjectModel、CBB、KiCad、`.eprj2` 或在线模型。下一批 621D7 进入 VoltageSpacing 整规则垂切，
  复用 D1 几何和 D6 单板模型，冻结完整 Finding 与报告。
