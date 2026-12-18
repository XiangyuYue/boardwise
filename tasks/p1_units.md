# P1b · 按单元的原生符号投影、图元来源与绑定缺口

基线 `0bc0f17` 的混合工作树（保留 P1a 的 SymbolPlacement/native_symbol_bindings 与 709–712 图元投影）。
本批只改 `parsers/schematic.py`（符号解析、SymbolDetail、单元/placement）、`core/symbolprofile.py`、
`core/model.py`（仅 SymbolPlacement，如必要）、`engines/v4circuitspec.py`，新增 `tests/test_p1_units.py`、
本文件与 `.tmp_p1_units/`。旗标、图幅、线组、既有测试/fixtures/证据一律不碰。

## 公开合同（新增，旧默认逐字节不变）

1. `schematic.SymbolDetail.units: dict[partId, SymbolUnit]`。`SymbolUnit` 是该 `partId` 自己的
   `offsets/pin_names/pin_types/pin_lengths/pin_rotations/pin_texts`，加上**只由本单元图元**求出的
   `body` 与 `primitives: tuple[SymbolUnitPrimitive, ...]`。每个 `SymbolUnitPrimitive` 保留
   `symbol/record_id/part_id/kind/points/closed/radius/radii/rotation/box`，图元类型覆盖
   `rect/poly/circle/arc/ellipse`（ARC/ELLIPSE 只进入本批新投影，不改既有 `collect_symbol_graphics`）。
   `SymbolDetail.units_refusal` 非空表示有图元没有归属到声明的 partId，此时所有单元投影都拒绝。
2. `symbolprofile.from_parsed_symbol(symbol, *, source="", unit=None)`：`unit=None` 走旧整符号路径，
   输出与 SHA 基线同；`unit=<partId>` 只用该单元脚与图元，要求 partId 被原生声明、单元分区完整、
   单元有脚且无共享脚尖、至少一个图元且每个图元都能算出包络；否则 `SymbolProfileError`。
   单元 profile 的 `symbol_ref` 仍是 SYMBOL uuid，另记 `unit`、`unit_count`、`unit_source`
   （`parsed-unit:<uuid>:<partId>`）、`primitive_count`、`primitive_kinds`、`source`。
   `symbolprofile.unit_profiles_from_parsed_symbol(detail)` 返回 `({partId: SymbolProfile}, {partId: 拒因})`。
3. `v4circuitspec.native_unit_bindings(model, unit_profiles)`：`unit_profiles` 以
   `(symbol_uuid, part_id)` 为键；逐设计ator、逐放置给出独立证据（unit、pinMatch、poseCalibrated、
   refusal、页/recordId/partId/pinNumbers）。成功条件是 profile 的 uuid/unit/source 都与本放置一致、
   脚号全集/名称/局部脚尖逐一相符、body 非空、姿态允许；整板适配是否支持另列，不冒充合并成功。
   `native_symbol_bindings(..., unit_profiles=...)` 与 `circuit_spec_from_design_model(..., unit_profiles=...)`
   为可选关键字：提供单元库后必须严格按单元命中，不以整符号补缺；多放置（U70）逐单元可成功，但整板仍以
   `multiple placements require separate unit bindings` 拒绝，绝不丢/伪合并。

## 消费者与回退

- 消费者 1（审计）：`collect_symbol_details(path)` → `unit_profiles_from_parsed_symbol(detail)` →
  `native_unit_bindings(board, unit_profiles)`；主代理用它逐件核对 U70 三单元及 6 个 ARC 本体。
- 消费者 2（整板导出）：`native_symbol_bindings(model, profiles, unit_profiles=...)` /
  `circuit_spec_from_design_model(model, profiles, unit_profiles=...)`；不传 `unit_profiles` 时与 P1a 完全一致。
- 回退：不传新参数即旧行为；源码恢复只用 `.tmp_p1_units/before/` 的 cp 备份 + SHA-256 核对，禁 git 写。

## 基线（`.tmp_p1_units/before/`，SHA-256）

| 文件 | SHA-256 |
|---|---|
| src/boardwise/parsers/schematic.py | 4f71d7c0f7ff8f63d2f245a61e90edc123ded1a2330d3285aa109f0cf8c77318 |
| src/boardwise/core/symbolprofile.py | 8094a14f07d0e2db4627daa9bfe2e86a5fa96fc59d128ecd418a63ace9dcd4fa |
| src/boardwise/core/model.py | d3bb6b626fcd5413dfedafa0346ec21aec0b4399cdada8173d25108c6f333930 |
| src/boardwise/engines/v4circuitspec.py | 120a69a9fc520b83e06f3b2129ba2bea15db51e264f41994b1c93a29c1225867 |

P1a 基线读数（`evidence/p1-identity/bindings.json`，历史证据不改）：1340 位号/1342 放置，
1333 accepted、6 `missing symbol body`、1 `multiple placements require separate unit bindings`，
15 导板成功/4 板拒绝。P1a 14 测试为本批回归基线。

## 6 个 “missing symbol body” 的真实原因（只读探针 `.tmp_p1_units/probe_body.py`）

H04-1 L1/L2/L3（`d7c38ad121223f43`）、H09-1 L2（`c2a4fae0ab0adc9f`）、H12-1 U68
（`957b904aca7342d3b780e7209261f8d6`）、H13-1 Lx（`ef6e1e294a5a3718`）的 SYMBOL 文档里
**各有 4 条 `ARC` 图元**（电感线圈），没有 RECT/POLY/CIRCLE/ELLIPSE；`_symbol_details_from_records`
的 body 只并 RECT/POLY/CIRCLE，于是 body=None。它们是“图元类型漏算”，不是没有图元。
本批不改旧整符号 body（P1a 基线不变），单元投影按 partId 归集并计入 ARC/ELLIPSE（圆弧用三点
精确包络、椭圆用旋转椭圆精确包络），这 6 个的单元可获得由原生 ARC 证据推出的本体；若任一图元
算不出包络或没有 partId 归属，仍明确拒绝，不拿 PART.BBOX 等未证明字段补。

H12-1 U70（`e8d751892c07438bbfd654458a48dbea`）：`parts_complete=True`，三个 partId
`NJM4580DQ/TR.1/2/3` 各 3 脚（1/2/3、5/6/7、4/8/9）；8 POLY+1 RECT+1 ELLIPSE 全部带 partId。
整符号 9 脚在 3 个坐标有跨单元重脚尖（故整符号 profile 拒绝）；单元 1/2 有 POLY 本体、单元 3
有 RECT+ELLIPSE 本体。三单元必须各自独立成功，整板 CircuitSpec 仍因一个位号多放置而拒绝。

## 兼容矩阵 / negative control

| 维度 | 本批覆盖 | 必须不变 / 未覆盖 |
|---|---|---|
| 整符号旧路径 | P1a 14 测试、旧 `from_parsed_symbol(detail)` body/JSON | 缺 `unit` 的旧 profile JSON/几何哈希不变 |
| 按单元 | U70 三单元、6 个 ARC-only 单单元（真实 H04/H09/H12/H13） | 错单元/错图元/错源/共享脚尖/缺本体必拒 |
| 完整分区 | `parts_complete` + 全部图元有声明 partId + 每图元包络可得 | 无 partId 图元、未知 partId、部分分区拒绝整个单元投影 |
| 多放置 | U70 三放置逐单元成功；整板仍拒 | 不丢放置、不把 9 脚合成任一单元、不伪合并 |
| 同脚数错符号 | 脚号/名称/局部脚尖/body 同一个但 symbol uuid 或 unit 不同 | 必须红 |
| V3/V4 在线、真机、容器全量、多板、CBB、旗标/图幅/线组 | **未覆盖**（离线 parser 单测） | 不声称整板/真机/全量兼容 |
| 既有 709–712 图元投影 | 不产改；`collect_symbol_graphics` 语义不变 | 旧输出/计数不变 |

负控与变异（cp 备份后改、测试先红、再 cp+SHA-256 恢复）：① 单元映射故意换成别的 partId/同脚数
错符号 → 单元绑定红；② 单元 body 故意取整符号 union 或删掉 ARC → 本体/边界断言红；③ 单元图元
归属/源字符串改错 → 来源断言红；④ `native_unit_bindings` 放过 source/unit 校验 → 绑定断言红。
