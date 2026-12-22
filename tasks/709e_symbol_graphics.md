# 709E — SYMBOL RECT/POLY 图元只读保真

## ① 前因后果

709D 已让 placed ATTR 在真实页上 37/37 对等。参考 `extract.load_symbol` 还保留
逐条 RECT/POLY；Boardwise `collect_symbol_details` 只把这些记录合并成 bbox，
无法核对二极管三角、阴极横杠等具体图元。严格按原始
`DOCHEAD.docType=="SYMBOL"` 过滤 `demo01_P1.esch2` 后，真实目标是 **12 条、
6 个 SYMBOL 文档：4 RECT + 8 POLY**；未过滤的 37 含其他文档和页矩形，已弃用。
本批只增加只读图元投影，不接入布局或渲染。

## ② 当前树状态

- HEAD：`dae4761b5efe1d0c0383d1b0a00a2eaacef28238`，混合未提交树。
- `schematic.py` 含 708A/B 与 709D，当前 SHA-256：
  `44653DBD2EA8C579DE0FBBD2B97F1CC3231EEDEA1078ABB17427C5DDD0D74E66`。
- 最近同树基线：709D 主审恢复后 **145 passed in 11.40s**；本批不重复无变化基线。
- 实施前备份到 `.tmp_709e/backup/schematic.py`，变异恢复只 cp+SHA。

## ③ 文件域与禁触清单

允许：`src/boardwise/parsers/schematic.py`、新建
`tests/test_709e_symbol_graphics.py`、本任务书、`evidence/709e/`、`.tmp_709e/`；
主代理验收后登记 `tasks/TASKMAP.md`。

禁止：`SymbolDetail` 字段扩展、BoardModel、JSON、geometry_hash、bbox 逻辑、
textmetrics/svgpreview/draw、epru_stream/eprj3/cli/symbolprofile、fixtures、
test_doc_claims、owner、其他线测试和文档、真机/daemon/参考 exe。CIRCLE 另批，
不得顺手扩大本批合同。

## ④ 交付物与验收

新增公共只读 `collect_symbol_graphics(path)`，复用 `load_epru_text`、
`_iter_schematic_records` 和现有坐标规范化，返回源序 frozen `SymbolGraphic` 列表。

- 仅原始 DOCHEAD `docType=="SYMBOL"` 内的 RECT/POLY；页级或其他文档图元排除。
- 每条至少含 `symbol`（DOCHEAD uuid）、`document`（全流 DOCHEAD 0 基序）、
  `record`（图元 envelope id）、`kind`、`points`、`closed`。相同 UUID 文档不得合并，
  document 索引必须使它们分别可辨。
- RECT `kind="rect"`，恰好两个点，依次对应源 x1/y1、x2/y2，不排序/不重建，
  `closed=None`；POLY `kind="poly"`，完整保留源点序与原始 closed。
- x 规范化，y 恰好一次 page→canvas，合法值按 COORD_PRECISION；malformed 坐标
  原值保留，不静默变 0。重复图元不去重。
- 既有 `collect_symbol_details` 的 bbox、`build_schematic_model`、JSON/hash 不变。

新测试至少覆盖：相同 UUID 两个 DOCHEAD、页矩形排除、RECT 角点顺序、POLY 点序/
closed、重复图元、malformed 坐标、record/document 身份、旧 bbox/模型不变。
聚焦跑新测试 + 709D 主审九文件，basetemp `.tmp_pt_709e`，不跑全量。

至少两项变异先红：按 symbol 合并/丢 document 身份；Y 不取反或 RECT 角点排序。
恢复 cp+SHA。主代理用真实样本逐条源序比较 12 条的 symbol/kind/points/closed，
并做删、增、翻 Y、交换顺序负控。

兼容矩阵：

| 维度 | 本批覆盖 | 不得声称 |
|---|---|---|
| SYMBOL RECT/POLY | 合成记录 + 真实 6 文档/12 图元 | 不宣称 CIRCLE/其他图元或 native render |
| 重复 SYMBOL UUID | 以 DOCHEAD 源序分别保留 | 不按 UUID 合并或 first/last-wins |
| `.esch2` / eprj3 文件夹 | 复用现有公共读取 | 不新增容器/多板承诺 |
| V3 `.epro2` | 既有聚焦回归 | 不新增 V3 真机或图元全量 |
| CBB / PCB / 页图元 | 排除，不进入本投影 | 不扩展为 CBB/PCB/页面图元合同 |
| 在线/离线 | 仅离线只读 | 不连接或写真机 |

## ⑤ 纪律与红线

零 git 写、零删除、零全量、零真机、零额外线 agent。不得复制第二套解析器、
从 bbox 反推、调宽断言、skip/xfail、改模型凑过或格式化他人 hunk。长命令带
超时，交卷前清理进程。

## ⑥ 预算与交卷格式

一个 coder，最多 40 步或 30 分钟。交回≤1500字：diff、命令→汇总、两项变异、
恢复 SHA、未覆盖；详细日志落 `.tmp_709e/` 或 `evidence/709e/`。主代理负责
关键 diff、独立测试/变异和真实 12 条逐点对账。
