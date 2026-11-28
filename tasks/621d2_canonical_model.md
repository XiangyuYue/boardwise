# 621D2 — canonical model 合同与 PCB 声明域垂切

- 母计划：`tasks/621_review_rust_migration.md` §4/§7；前置 621A/B/C/D1 已完成工作树聚焦验收。
- 状态：**D2A/D2B 实现与聚焦验收完成（工作树）；默认仍 off，未开放 auto，未跑全量**。
- 归属：shared 集成锁。默认只许 `off` / `require`；失败具名，不回退 Python。
- 非目标：不翻译完整 EPRU parser、DesignModel、`core/livepath.py` 或全部 BoardGeometry；不改任何规则判据、Finding、报告、退出码、CLI 参数或绘制线文件。

## 1. 首域裁决与两个真实消费者

先序列化 **PCB declarations**，不是完整 DesignModel。原因是现有源码给出了一个边界小、字段封闭、
空值语义已有真实钉子的模型域，而完整 DesignModel 同时牵涉页/板身份、重复位号、unproven、
CBB 端口与 pin_wires，不能借一个 ROBOT 样本假装冻结。

首个 Rust 垂切是：

```text
Python EPRU 行框 + 既有 parse_id_tuple 归一化
  → canonical declaration records
  → 一个 boardwise-cli model 进程
  → canonical PCB declarations JSON
  → Python LayerInfo / StackupEntry / NetMeta
  → 原 PcbContext 与其余 Python 几何解析
```

两个真实消费者：

1. `core.highspeed.identify_diff_pairs`：读取 `BoardGeometry.net_meta`，消费差分组、极性声明；
2. `core.measure.read_stackup`：读取 `BoardGeometry.layers` 与 `stackup`，消费物理叠层和铜层。

`build_board_geometry` / `extract_board` 的完整 BoardGeometry 相等是 negative control：除这三个
声明集合外，焊盘、走线、铺铜、丝印、板框、stats 和派生网索引一个比特的语义都不许变。
本批不是原始 EPRU parser 接管：ZIP/folder 容器、行框、ticket/client 一致性视图和 `parse_id_tuple`
仍由 Python 执行；Rust 接管的是归一化记录到 canonical model 的声明投影。

## 2. D2A：版本化输入合同

`boardwise-cli model` 从 stdin 读 `boardwise.canonical-model-input/1`，不向 stdout 之外的任何
仓库文件、schema 或工程路径读取数据。一次可携带多块板；生产上每个 `collect_pcb_context` 至多一批，
绝不逐 LAYER / LAYER_PHYS / NET 记录起进程。

```json
{
  "schema": "boardwise.canonical-model-input/1",
  "domain": "pcb-declarations",
  "documents": [{
    "queryId": "pcb0",
    "identity": {
      "source": "tests/fixtures/public.epro2",
      "boardUuid": "board-uuid-or-empty",
      "title": null,
      "editVersion": "4.1.94"
    },
    "records": [
      {"kind": "layer", "key": 1,
       "body": {"layerName": "Top Layer", "layerType": "TOP"}},
      {"kind": "stackup", "key": 15,
       "body": {"zIndex": 1002, "material": "内层铜厚", "thickness": 0.598,
                "permittivity": 0, "lossTangent": null}},
      {"kind": "net", "key": "D+",
       "body": {"differentialName": "DP1", "isPositiveNet": false,
                "equalLengthGroupName": null}}
    ]
  }]
}
```

封闭规则：

- root 只有 `schema/domain/documents`；`domain` 当前只认 `pcb-declarations`，其他值具名拒绝。
- document 只有 `queryId/identity/records`；identity 只有 `source/boardUuid/title/editVersion`。
  `boardUuid` 没有宿主身份时是空串，不从标题、位置或哈希发明；title/editVersion 的 null 是 unknown，
  不是空字符串或零。
- record 只有 `kind/key/body`。`kind=layer|stackup` 时 key 是既有 `parse_id_tuple` 已解析的 JSON integer；
  `kind=net` 时 key 是非空字符串。body 是原始记录对象，缺 body 的记录在 Python 投影前按旧行为跳过。
- records 保留文件相对顺序；未知原始 body 字段允许存在但本域不得读取。queryId 唯一、非空，结果按原序回接。
- 所有进入 canonical model 的数值必须有限；JSON bool 不得冒充 number/integer。无法表达的输入整批拒绝，
  不截断、不部分回答、不静默换成 Python。

## 3. D2A：版本化输出合同

输出 root 为 `boardwise.canonical-model/1`，只有 `schema/domain/results`；每个 result 只有
`queryId/identity/declarations`。identity 必须与请求逐字段相同。

```json
{
  "schema": "boardwise.canonical-model/1",
  "domain": "pcb-declarations",
  "results": [{
    "queryId": "pcb0",
    "identity": {"source": "tests/fixtures/public.epro2", "boardUuid": "board-uuid-or-empty",
                 "title": null, "editVersion": "4.1.94"},
    "declarations": {
      "layers": [{"layerId": 1, "name": "Top Layer", "layerType": "TOP"}],
      "stackup": [{"layerId": 15, "zIndex": 1002, "material": "内层铜厚",
                   "thickness": 0.598, "permittivity": null, "lossTangent": null}],
      "netMeta": [{"name": "D+", "diffPair": "DP1", "diffPositive": false,
                   "equalLengthGroup": null, "netClass": null,
                   "declaredDiffWidth": null, "declaredDiffGap": null}]
    }
  }]
}
```

字段与 Python dataclass 一一对应，但 dict 改成有序数组以保留文件序，不能用字符串化 layer id 丢类型：

- `layers` 对应 `dict[int, LayerInfo]`。重复 layer id 是「首次位置、最后值」，与 Python dict 赋值一致。
- `stackup` 对应 `list[StackupEntry]`，按 zIndex 稳定排序；同 zIndex 保持文件序。thickness 单位仍是 mil。
  permittivity/lossTangent 只在数值 > 0 时保留，缺失、非数值、零和负数均为 null，绝不写成 0.0。
- `netMeta` 对应 `dict[str, NetMeta]`，重复网名同样是「首次位置、最后值」。EasyEDA 的
  netClass/declaredDiffWidth/declaredDiffGap 在本域恒 null；它们留在 canonical NetMeta 中是为了
  KiCad 共用同一模型，不是本批宣称迁移 KiCad parser。
- diffPair/equalLengthGroup 沿用 `_net_name`：None → null，其他值经 Python 等价 str+strip，空串 → null。
  diffPositive 只接受原始 JSON bool，其他类型均 null，不得把字符串 "false" 读成 true。
- thickness 沿用 `_as_float`；zIndex 沿用 `int(_as_float(...))` 的向零截断。canonical JSON number 必须有限。
- Python 适配器严格校验 root/result/declarations/各行的封闭字段、queryId、identity、类型、有限数与 null；
  再重建 dataclass。后端错误统一 `ReviewMathBackendError`。

合同文件：`contracts/json/canonical-model-input-v1.schema.json` 与
`contracts/json/pcb-declarations-v1.schema.json`。生产 CLI 不读它们；Python/Rust 测试用同一套
schema 子集验证正反例。后续 DesignModel 或其他 PCB 域必须新增显式 domain 和版本化字段，不能往本域
塞可选垃圾字段，也不能把「未传输」与「传输了空集合」混为一谈。

## 4. 规模、进程与错误

- 上限：4096 documents / 262144 条内部 declaration records / 64 MiB 输入 / 60 s Python 超时。
  Python 与 Rust 都在计算前执行 documents/records 上限；超限整批拒绝。
- 空 documents 零进程并返回空结果；有 documents 即使 records 为空也要正常返回三个空声明集合。
- 成功：stdout 一个 canonical JSON，stderr 空，exit 0。输入/语义错误：stdout 空，stderr
  `boardwise.cli-result/1`（`command=model`、`error.code=BAD_REQUEST`），exit 2。参数错误沿用
  `stdin_projection` 的纯 usage 文本 exit 2。
- 复用 `core.reviewmath.run_document`，禁止另造 runner、环境变量或 fallback。缺二进制、超时、非零、
  stderr、坏 JSON、响应身份/类型/数量不符都在 `require` 下具名失败。
- ROBOT 基线：62 layers / 13 stackup rows / 46 netMeta，声明 canonical SHA-256
  `1a6b4a1821ec212e6a8db65faa1aaf37572875f41eb0818f1bfe25681d0d9a31`；
  1 个声明差分对 `DP1: D-/D+`，4 个物理铜层。
- 第二公开锚：92 layers / 13 stackup rows / 87 netMeta，声明 SHA-256
  `a5a77828e6b078b4ace13750060e0ab5ce29153ae90f2de6dd136acea59dec43`；
  `DP1: D-/D+`、`DP2: CAN_L/CAN_H`。哈希口径是三个数组的 dataclass 字段、`sort_keys=True`、
  紧凑 UTF-8 JSON；生产响应另含 envelope，二者不得混写。

## 5. 文件域与实施顺序

1. D2A：本任务书、两份 JSON schema、canonical 基线探针（只放 `.tmp_621d2/`）。
2. Rust：新 `boardwise-core/src/model.rs`、`boardwise-cli` 的 model 接线与新 model 测试；
   `lib.rs/main.rs` 只加模块和命令分派。不得改 geometry/review-math 算法与旧差分 golden。
3. Python：新 `core/modeljson.py` 负责请求/响应与 dataclass 重建；`parsers/epru.py` 只增加声明记录
   投影及 require 分支；`contracts/module-owners.json` 与 `tests/test_owner_rules.py` 同步 168→169。
4. 新 `tests/test_621d2_canonical_model.py`；既有 182/epro2/038F4/P/P1 测试不得改宽。
5. 文档由主代理收口到 `docs/rust-platform.md`、母计划和本文件验收记录。不得改绘制线生产文件。

开工前已核：HEAD `961b3b7`，工作树混合未提交；621A/B/C/D1 与外部绘制线改动都不得覆盖。
本批修改既有文件前先 `cp` 到 `.tmp_621d2/backups/<side>/` 并记 SHA-256；恢复只用 `cp + SHA-256`。

## 6. 验收矩阵与 negative control

| 维度 | 本批实际覆盖 | 必须不变 / 不得声称 |
|---|---|---|
| V3 / `.epro2` | ROBOT 与第二公开板 off/require；完整 BoardGeometry、两消费者相等 | 不声称 V3 真机或全部归档覆盖 |
| V4 / `.eprj3` | 用既有 038F4 合成 folder 造含声明的单板与双板；离线 off/require | 不声称 V4 真机、真实多板夹具或 CBB 覆盖 |
| `.eprj2` | 既有拒绝边界不动，未覆盖 | 不得把 `.epro2` 结果外推给它 |
| 在线 / 离线 | 仅离线；connector/daemon 未改 | 不声称在线模型或宿主网表一致 |
| 单 / 多板 | 单板一批；合成双板逐 context 各一批，身份不串 | 重复 PCB 双审仍须 038P1 拒绝；分歧库仍须拒绝，不得借本批去重或合库 |
| 普通器件 / CBB | 只读 PCB 声明，器件/CBB 模型未迁移 | CBB 端口未展开仍是 unproven，不能因声明空而说无器件/无网 |
| KiCad | canonical NetMeta 保留 KiCad 字段，但 parser 未接入 | 不声称 KiCad Rust 化或兼容增强 |

negative control：off 零 Rust；其余 PCB 几何与 stats 完全相等；空 body 不生成 NetMeta；未知 body 字段
不进入模型；重复 PCB/分歧库的 038P1 拒绝不变；缺二进制/坏响应/超上限绝不回退；原有 17 个 differential
case 与 621A/B/C/D1 结果不变。

## 7. 测试、变异与性能

- 聚焦：新 621D2、`test_182_highspeed_scaffold.py`、`test_epro2_model.py`、`test_epru_parser.py`、
  038F4/F5/P/P1、621A/B/C/D1、540c、owner/layer/doc/hygiene。按实际红项只扩对应邻域，不默认全量。
- Rust：fmt、Clippy、默认并行 workspace test；真实二进制不得 skip。
- 合成负例：错 schema/domain/queryId/identity/封闭字段、bool 冒充数值、非有限、重复 id、重复 layer/net
  的首次位置最后值、同 zIndex 稳定序、空 body、超 documents/records/bytes、超时与非零。
- 主代理至少两项独立变异并先红后 `cp + SHA-256` 恢复：建议 off 误走 Rust、diffPositive 接受非 bool、
  非正介电常数写成 0、重复声明顺序改错、空 records 不起进程误判。
- 性能：ROBOT declarations 的 off/require 交替三轮去首对，记录 median、进程数、records 数；不预设加速，
  不用一次启动耗时宣称 parser 全面提速。
- 完成只表示「PCB 声明模型在源码 require 下由 Rust 投影，两个消费者及完整 BoardGeometry 与 Python 一致」。
  不表示完整 parser/DesignModel 迁移、默认 Rust、auto、exe/pip、真机或发布完成。

## 8. 验收记录（2026-11-25）

- **实现与主代理复审**：Rust 新 `model.rs` / 两侧 model 测试 / 两份 schema；Python 新
  `core/modeljson.py`，`parsers/epru.py` 每 context 一批，owner=169。复审收紧三处：canonical
  record.body 必填且为 object（空 body 只在 Python 投影前跳过）、响应 netClass 非 null 必拒、
  旧二进制缺 model 不得 skip。621D 原进程测试按 `argv[1]` 只数 geometry，原 12 查询/shape/Finding
  断言未放宽，model 批由本批自数。
- **主代理 Python 联合邻域**：621A/B/C/D1/D2、182、epro2/epru、038F4/F5/P/P1/W、88/88F、
  125/125b/127b/#85、126A/C、516、540c、owner/layer/doc/hygiene、017 →
  **1188 passed / 4 failed in 40.79s**。4 红仍为其他线 `test_540c_contracts` 的 CLI help/argparse
  漂移，本批未改 CLI，不称全绿、不陪跑。子代理聚焦复核 **214 passed / 0 skipped**，其中真实
  require、V4 合成单/双板均实际运行。
- **Rust 主代理终验**：fmt、Clippy 零告警；默认并行 `cargo test --workspace`
  **271 passed / 4 ignored / 0 failed**（20 个 suite；4 个既有可选语料未启用，不计通过）。
  新 core model 19、CLI model 7 均通过。旧 Python/Rust differential **17/17**，双侧规范化 SHA-256
  均为 `6643840603f19db157813802b18ecf8af359e7d5bf202cf70bfc87bba9e27833`。
- **两个真实消费者与基线**：ROBOT 62/13/46、SHA `1a6b4a18…`；第二公开板 92/13/87、SHA
  `a5a77828…`，off/require 完全相等。`identify_diff_pairs`、`read_stackup` 与完整 BoardGeometry
  均相等；ROBOT DP1 与第二板 DP1/DP2 极性不变。合成 eprj3 单/双板逐 context 各一批、身份不串；
  038P1 的重复 PCB/分歧库拒绝未改。一次 `run_pcb_review` 的既有双 context 会产生 model×2 +
  geometry×1，不伪称整次审查只有一个进程。
- **性能**：ROBOT 共 121 个声明行，`collect_pcb_context` 交替四轮去首对，off median
  **0.0198834 s**、require median **0.0445920 s**；off 零进程、require 每 context 一个 model 进程。
  证据 `.tmp_621d2/perf-declarations.json`。这个小域当前受进程启动成本支配，不宣称加速，默认 off。
- **主代理独立变异**：漏拒非 null netClass → `1 failed, 1 passed`，恢复后 `2 passed`；
  stackup 同 zIndex 反向 layer-id tie-break → `1 failed`，恢复后 `1 passed`。两次均 `cp+SHA-256`
  恢复且哈希相同。首次同向 tie-break 没有改变顺序，判定无效变异，未计入。
- **边界**：未跑 Python 全量、未做真机/发布/exe/pip 打包或默认切换；未迁移完整 EPRU parser、
  DesignModel 或 KiCad，未覆盖 `.eprj2`、在线与 CBB。下一批 621D3 进入 PCB 侧 DesignModel
  connectivity 合同，仍须先列消费者、null/unknown、身份和兼容矩阵，不直接翻译整个 parser。
