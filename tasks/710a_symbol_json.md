# 710A — 参考 `kind="symbol"` JSON 的专用只读入口

## ① 前因后果

709F 已用临时 SCH_PAGE 证明 SS34 的 `symbolDoc` 能被 Boardwise 完整读取，
机器保真通过，但独立视觉未通过。外层 `kind="symbol"` JSON 仍无生产直读。
SS34 与 BSS138 实测均为一个 unit、一个 PART、一个 SYMBOL DOCHEAD，分别 17/20
条记录，外层 symbolUuid、unit id、PIN 顺序与内部一致。本批只关闭这个专用
容器直读缺口，不把库文件变成 0/0 工程，也不改变视觉裁决。

## ② 当前树状态

- HEAD：`dae4761b5efe1d0c0383d1b0a00a2eaacef28238`，混合未提交树。
- `elibz.py` SHA：`1074039C810DB7E8FDBFBCC3946E2AF79A374057E23B4593BA8EF6065C658C43`。
- `schematic.py` SHA：`560622EAC4ADD5E6F9BD14B2A13795DC6CE06D234B176AFDB52B8BA8D271A1AB`。
- 709F 无生产改动；其 SS34 独立视觉 FAIL 仍有效。
- 实施前两文件备份至 `.tmp_710a/backup/`，变异恢复只 cp+SHA。

## ③ 文件域与禁触清单

允许：`src/boardwise/parsers/elibz.py`、`src/boardwise/parsers/schematic.py`
（仅抽取 709E 既有循环为可复用私有 helper）、新建
`tests/test_710a_symbol_json.py`、本任务书、`evidence/710a/`、`.tmp_710a/`；
主代理验收后登记 `tasks/TASKMAP.md`。

禁止：新模块、load_epru_text、BoardModel、CLI/DSH、SymbolDetail 字段、JSON/hash、
布局/渲染、fixtures、test_doc_claims、owner、其他线测试和文档、真机/daemon/
参考 exe。不得复制 graphics 解析或另造第二套记录解析器。

## ④ 交付物与验收

在 `elibz.py` 增加 `SymbolJsonError`、`SymbolJson` 与 `load_symbol_json(path)`：

- 专用读取，不经 `load_epru_text`，不追加 SCH_PAGE，不生成空工程。
- 原文件与记录流分别 SHA-256；返回 detail、graphics tuple、symbol_uuid/title/
  editor_version、source/stream hash，并提供 `source` 与 `symbol_profile()`。
- 首版严格要求：kind=symbol、非空 symbolUuid、恰一 unit、恰一 PART、全流恰一
  DOCHEAD 且 docType=SYMBOL；外层 UUID=DOCHEAD.uuid、unit.id=PART envelope id、
  name=META.title、units.pins 与 PIN 出现顺序对应的 Pin Number 完全相等。
  多 unit/PART/DOCHEAD、额外非 SYMBOL 头、单侧改号、坏尾记录均拒绝。
- `SymbolJsonError` 给出具体原因；空文件、坏 JSON、缺 symbolDoc、malformed
  record 不得静默通过。
- schematic 只把 709E 现有投影循环抽成 `_symbol_graphics_from_records(records,
  documents)`，路径与 JSON 两路复用；`collect_symbol_graphics` 真实 12 条不变。

新测试只用合成 JSON：完整 detail/graphics/profile、无页 EOF、上述身份负控、
PIN 顺序、hash、多单元/多文档/坏尾、旧 elibz2 不变。聚焦包含新测试、038Q4、
709D/E 及其邻域，basetemp `.tmp_pt_710a`，不跑全量。

至少两项变异先红：去掉外层 UUID 校验；用错 pin key 或去掉 PIN 顺序校验。
恢复 cp+SHA。主代理另对 SS34/BSS138 做真实读取，并将 SS34 与 709F 临时页
结果逐字段对账；视觉 FAIL 不因本批关闭。

兼容矩阵：

| 维度 | 本批覆盖 | 不得声称 |
|---|---|---|
| `kind=symbol` JSON | 单 unit/PART/DOCHEAD 合成 + SS34/BSS138 | 不宣称多单元、多文档或任意 JSON |
| `.elibz2` | 038Q4 既有回归 | 不改 ZIP/manifest/continuation 合同 |
| detail/graphics/profile | 同一次记录流、共享 helper | 不改 geometry_hash 或原生渲染 |
| `.esch2` | 709E 真实 12 条复验 | 不回退路径读取行为 |
| CBB / PCB / 多板 | 未覆盖 | 不扩展为工程/PCB 容器 |
| 视觉 / 真机 | 未覆盖；709F FAIL 保留 | 不用直读成功替代视觉或真机 |

## ⑤ 纪律与红线

零 git 写、零删除、零全量、零真机、零额外线 agent。不得伪装空工程、复制解析、
调宽断言、skip/xfail、改模型凑过或格式化他人 hunk。长命令带超时，交卷前
清理进程。

## ⑥ 预算与交卷格式

一个 coder，最多 40 步或 30 分钟。交回≤1500字：diff、命令→汇总、两项变异、
恢复 SHA、未覆盖；详细日志落 `.tmp_710a/` 或 `evidence/710a/`。主代理负责
关键 diff、独立测试/变异与 SS34/BSS138 真实对账。
