# 710B — 单文档多 unit 符号与全 40 语料

## ① 前因后果

710A 的专用 JSON 读取在参考全库实测 **39/40 通过、662 PIN、82 图元**；
唯一 `STM32MP157DAB1.json` 因 4 unit 被拒。独立枚举证实它有 1 DOCHEAD/META、
4 PART，unit/PART ID 序列一致，PIN 为 97/84/73/100 共 354 且全局唯一，
每 PART 一个 RECT，逐 unit PIN 顺序全对。combined bbox 与四个 unit bbox 不同，
不能返回混合 profile。目标是在不回归 39 个单单元样本的前提下达到
**40/40、1016 PIN、86 图元**。

## ② 当前树状态

- HEAD：`dae4761b5efe1d0c0383d1b0a00a2eaacef28238`，混合未提交树。
- `elibz.py` SHA：`787F28B23DED4F9D2B0F8B847C3A7045F570966406C48A6E653D183140638DEA`。
- `schematic.py` 保持 `EA12D57B4FEA1CCD3EC6079F5A170084E530BA8CFC763ED02F5ADC39F5A7A9F2`，本批不改。
- 聚焦基线 **215 passed**；39 个单单元 profile 的 JSON/body/hash 已冻结到
  `evidence/710b/corpus-baseline.json`。
- 709F 视觉 FAIL 继续有效。

## ③ 文件域与禁触清单

允许：`src/boardwise/parsers/elibz.py`；
`tests/test_710a_symbol_json.py` 仅多单元拒因相关 hunk；
新建 `tests/test_710b_multiunit_symbol_json.py`；
本任务书、`evidence/710b/`、`.tmp_710b/`；主代理验收后登记 TASKMAP。

禁止：schematic.py、load_epru_text、BoardModel、CLI/DSH、SymbolDetail 字段、
JSON/hash 合同、布局/渲染、fixtures、test_doc_claims、owner、其他线测试和文档、
真机/daemon/参考 exe。不得返回 combined profile 冒充单个可绘制实例。

## ④ 交付物与验收

扩展 `load_symbol_json` 到**单 DOCHEAD、多 PART/unit、PIN 编号全局唯一**：

- combined detail/graphics 只作原始保真；新增 `unit_profiles`（稳定 tuple 的
  `(unit_id, SymbolProfile)`）。每个 profile 必须由该 partId 过滤的 records 经既有
  `_symbol_details_from_records` / `from_parsed_symbol` 生成，不能从 combined
  body 反推或混合。
- 单单元 `symbol_profile()` 的旧 JSON/body/hash/notes 不变，显式 unit 与无参一致；
  多单元无参 `symbol_profile()`、未知 unit id 均具名拒绝，不默认选第一个。
- units/PART ID 非空、唯一、序列一致；每个 PIN 的 partId 必须属于已声明 PART，
  逐 unit 按 PIN 源序核对 units.pins；交错 PIN 流正例按单元内源序判断。
- PIN 的 ATTR partId 必须与所属 PIN 的 PART 一致；图元 partId 也必须已声明，
  孤立图元拒绝。缺/额外 PART、重复 unit、跨单元错挂（总数不变）、跨单元重复
  编号、未知 partId、额外 DOCHEAD 均拒绝。
- 全局 PIN 唯一是本批限制，不宣称所有多单元符号；重复编号仍需后续复合键合同。

新测试覆盖：两个以上 unit 的完整 detail/graphics/逐 unit profile、交错 PIN、
无参/未知/重复 unit 拒绝、上述全部归属负控、单单元兼容。710A 原“多 unit 必拒”
测试只能按新合同改为具体的非法多单元拒因，不得删弱断言。

聚焦：710A/B + 710A 的 11 文件基线，basetemp `.tmp_pt_710b`，不跑全量。
至少两项变异先红：多单元无参返回 combined/首个 profile；漏掉逐 unit PIN 或
PART 归属校验。恢复 cp+SHA。

主代理另验：

1. 全 corpus **40/40、1016 PIN、86 图元**，无拒绝/异常/缺样；
2. 原 39 个单单元 profile 与 baseline 逐字段一致；
3. STM32 四 unit 97/84/73/100、独立 raw bbox 一致；
4. 仅 `.4` 半宽 45→50 时 combined 不变、仅 `.4` profile 改变，其余三个不变。

兼容矩阵：

| 维度 | 本批覆盖 | 不得声称 |
|---|---|---|
| 单 DOCHEAD 多 unit | 合成 + STM32 四 unit | 不多 DOCHEAD、不任意多单元 |
| PIN 编号 | 全局唯一 1016 全库 | 重复编号的复合键未支持 |
| 几何 | 逐 unit profile，独立 bbox/变异隔离 | combined 不作可绘制实例 |
| 原 39 单单元 | 逐字段 profile 兼容 | 不改旧 JSON/hash/notes |
| CBB / PCB / 多板 | 未覆盖 | 不扩展为工程模型 |
| 视觉 / 真机 | 未覆盖；709F FAIL 保留 | 不以读取成功替代视觉 |

## ⑤ 纪律与红线

零 git 写、零删除、零全量、零真机、零额外线 agent。不得选第一个 unit、混合
几何、复制 parser、调宽旧断言、skip/xfail 或格式化他人 hunk。长命令带超时，
交卷前清理进程。

## ⑥ 预算与交卷格式

一个 coder，最多 40 步或 30 分钟。交回≤1500字：diff、命令→汇总、两项变异、
恢复 SHA、未覆盖；详细日志落 `.tmp_710b/` 或 `evidence/710b/`。主代理负责
关键 diff、独立测试/变异、40 语料与 STM32 隔离验收。
