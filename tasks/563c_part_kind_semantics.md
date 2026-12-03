# 563C — 器件 kind 证据投影（首批器件语义）

- 状态：方案，待 697 完成后实施（同一 commands/tests 文件域串行）。
- 来源：563/652 留下「器件功能语义」。本批只把既有 `core.partkind.classify_part` 的判型与证据带入函数层；不把 kind 等同于 decap/filter/driver 等电路功能。
- 归属：shared + 两线只读出口。不得另建第二套器件分类词表、不得改 Finding/severity/verdict/布局。

## 1. 纯函数合同（不改 circuitSemantics/1）

在既有 `core/circuitsemantics.py` 增加，不新建语义模块：

- `compile_part_kinds(view, *, library=None) -> dict`，纯、确定性，输出
  `schema: "boardwise.partKindProjection/1"` + `parts[]`。
- 每个源实例一条 `{designator, source_id, pin_count, kind, basis, reason}`；同名实例不合并，
  同 source_id 的重复实例也不挑选。`kind/basis/reason` 必须来自 `classify_part`，
  `unknown` 与空 basis 照实保留。
- `part_kind_for(view, designator, source_id) -> dict | None` 供两个出口按已解析实例取同一记录；
  不重新解析歧义位号。
- `part_kinds_to_c(projection) -> str`：首行 `// boardwise.partKindProjection/1`，每条
  `part_kind("REF@source", "kind", "basis");`，复用既有字符串/实例转义。
- `verify_part_kinds(view, projection) -> bool`：重算并用既有 `_strict_equal` 整体对拍。

`library` 只能由调用方显式传入；CLI 本批不传，**不读默认货架、不做文件/网络 I/O**。
raw Netlist 的 `Value`、`Supplier Footprint`/`Footprint`、`Manufacturer Part`、`DeviceName`
只按现有 candidate 的字段口径适配成 `PartDeclarations` 后交给 `classify_part`；
DesignModel 直接读其 Component。不得复制一份分类词表或修改 `partkind` 的既有优先级。

`boardwise.circuitSemantics/1` 的 parts/pins/nets/relations/unknowns、digest、to_c、verify
全部不变；新 projection 是独立 `/1`，不往旧 relations 里塞 `part_kind`。

## 2. 两线出口（无新 CLI 参数、无 DSH 参数变化）

`review-net --part REF` 与 `draw explain --part REF` 在既有 `partDescription` 增加
`partKind` 对象，内容就是 `part_kind_for` 的同一记录。summary/net/connection 不变，
`boardwise.netQuery/1` 与退出码不变。两个出口同一 view/实例的 `partKind` 必须一致。

这只是器件判型证据出口，不新增 decap/filter/driver/opamp/power_path、信号方向、
地/电源功能或跨板同名相连。DSH 无需新参数；其 text transport 原样带出该字段。

## 3. 文件域（697 串行后）

- `src/boardwise/core/circuitsemantics.py`
- `src/boardwise/commands/reviewnet.py`、`drawexplain.py`
- 新 `tests/test_563c_part_kind_semantics.py`
- `tests/test_652_review_net.py`、`test_652_draw_explain.py`（仅 partKind 与双门一致性）
- `docs/circuit-semantics.md`、本任务书
- 备份/日志 `.tmp_563c/`

禁改：partkind 词表/优先级、旧 SemanticProgram、candidate、CLI 参数/contracts、DSH 源码、
生产规则、fixtures、其他线文件。若 raw Netlist 适配必须改 partkind/candidate 才能避免重复，
先停下交主代理裁定，不自行扩域。

## 4. 测试与 negative control

- raw Netlist 与 DesignModel 各覆盖：普通 R/C/IC、同名两实例、unknown。
- 关键反例：`U` 位号 + `330kΩ 厚膜电阻` 元数据必须 resistor 而非 IC；不得只看 U 前缀。
- 不传入 library 时不得读取货架；`kind=unknown` 不得编造理由。
- 两 CLI 的 partKind 一致；旧 summary/net/connection 与 circuitSemantics/1 全部测试不变。
- C 文本转义、同名实例分行；改 kind/basis/reason/任一例后 verify 失败。
- 聚焦：563/563C/652/owner/layer/540_cli_review+draw/doc_claims，独立 basetemp。
- 两项变异：丢掉 raw Netlist 元数据适配使 U 电阻变 IC 必须红；一个出口漏 partKind
  或两出口记录不同必须红。cp 备份、cp 恢复并核 SHA-256。

零 git/worktree、零 rm/unlink/rmSync、零全量、零真机、零版本/发布/部署。
子代理最多 35 步/25 分钟；主代理随后独立 diff、聚焦测试与变异。

## 5. 边界

不声称器件功能语义全部完成；CBB 内部、跨板关系、货架增强、decap/filter 等功能关系、
真实多板样本仍分别立项。V3 宿主不新增适配，legacy 容器读取不变。


## 6. 主代理验收（2026-12-01）

- 初审发现两项同源缺陷并已返修：同 designator+同 source_id 的重复实例曾抄第一份判型；
  `classify_part(None,…,library)` 曾使显式货架失效。现按源对象逐实例读取，非唯一实例查询返回 None，
  显式货架经真实 Component/shim 进入既有 039 闸；CLI 仍不读默认货架。
- 聚焦 **218 passed**，恢复后 563C+652 **81 passed**。父级变异：`part_kind_for` 改回挑第一份 →
  **1 failed / 13 passed**；分类改回 component=None → **1 failed / 13 passed**。均 cp 恢复，
  SHA-256 `51905416b49753dfa186d9765c9196d0f48379dfd0875210c8b7898855b93549`。
- 子代理先前已验 raw 元数据缺失 **5 failed**、单门漏 partKind **3 failed**，以及源对象抄第一份
  **5 failed**。`circuitSemantics/1`、697 双端身份、其它三种 netQuery 不变。
- 状态：工作树完成、未提交未推送；未做新真机/全量。本批只完成器件 kind 证据，不宣称
  decap/filter/driver 等功能语义、CBB 内部或跨板关系完成。
