# 709D — placed component ATTR 文字几何保真

## ① 前因后果

参考项目 `harness/tools/extract.py` 能输出 `placedAttrs`：同页 COMPONENT
直接拥有的、带 x 的 ATTR，含 parent/key/value/x/y/rot。真实
`demo01_P1.esch2` 实测有 **37 条**（6 Designator、11 Name、5 Global Net Name，
另有 Symbol 和图框文字）。Boardwise 的 `_Instance.attrs` 只保留字符串值，坐标、
rotation 及其他文字字段没有只读投影。708A/B 已解决 PIN 与其文字保真，709B/C
已打通独立页读取和 CLI；本批只补 placed ATTR 的只读保真，不碰布局器。

## ② 当前树状态

- HEAD：`dae4761b5efe1d0c0383d1b0a00a2eaacef28238`，混合未提交工作树。
- `src/boardwise/parsers/schematic.py` 含 708A/B 改动，当前及备份
  `.tmp_709d/backup/schematic.py` SHA-256 均为
  `1244A4FCBD54B9A93BAB74085DB9D43B76C66897153E983856DF5456E2579BA8`。
- 基线：708A/B、709B/C、042、040、038、020 聚焦 **136 passed in 11.16s**。
- 变异恢复只能 cp+SHA；不得用 git 恢复混合树。

## ③ 文件域与禁触清单

允许：`src/boardwise/parsers/schematic.py`、新建
`tests/test_709d_placed_attr_fidelity.py`、本任务书、`evidence/709d/`、
`.tmp_709d/`；主代理验收后登记 `tasks/TASKMAP.md`。

禁止：`epru_stream.py`、`eprj3.py`、`symbolprofile.py`、cli.py、textmetrics、
svgpreview、draw/review/bridge/connector/DSH/Rust、fixtures、test_doc_claims、
owner 清单、其他线测试和文档。不得改 BoardModel、既有 JSON、geometry_hash 或
布局/审查结论。真实工程、编辑器、daemon、参考 exe 均禁触。

## ④ 交付物与验收

新增公共只读 `collect_placed_attributes(path)`（名称可在主审前按仓库风格微调），
必须复用 `load_epru_text`、`_iter_schematic_records`、`_split_page` 和现有坐标规范，
不另写容器/分页解析器，也不从 `_Instance.attrs` 反推已丢失的几何。

- 只收同页 `ATTR.parentId` 直接指向 COMPONENT **record_id** 的记录；关联键是
  `(page_uuid, record_id)`。`container_id/partId` 只用于 NO_CONNECT，不得误用。
- 不过滤 key；严格以 `x is not None` 为 placed 条件。保留源顺序和重复项，不按
  `(parent,key)` 去重。返回 frozen dataclass `PlacedAttribute` 或等价稳定记录，
  至少含 page/parent/key/value/x/y/rotation；parent 明指 record id，rotation 只用
  这个名字，不同时造 `rot`。
- value 保留原文（包括空串/空白/None）；x/y 走既有规范化，y 只取反一次，
  malformed 坐标保留原值而不是变 0 或静默丢弃。fontSize/align/valueVisible 可保留
  原值，字段命名要清楚，不要求本批增加消费者。
- PIN/wire/其他页 ATTR 不得混入；跨页同 record id 必须各归各页。
- 新测试必须让 `record_id != container_id`，含跨页同 ID、重复源序、missing x、
  malformed x/y、PIN/wire 负例；同时证明既有 `build_schematic_model` 和
  `collect_symbol_details` 读数不变。

聚焦测试：新测试 + 基线八文件，pytest `--basetemp=.tmp_pt_709d`，不跑全量。
至少两项变异先红：误用 container_id/忽略 page；y 不取反或重复取反。恢复 cp+SHA。
主代理另用真实参考页按 `(parent,key)` 多重集合逐项核对 37 条的
value/x/y/rotation，并对重复/错页做负控。

兼容矩阵：

| 维度 | 本批覆盖 | 不得声称 |
|---|---|---|
| 独立 `.esch2` / eprj3 文件夹 | 新投影的合成页 + 主代理真实独立页 | 不宣称任意工程/全样本 |
| V3 `.epro2` | 既有 040/042/020 回归，坐标行为不变 | 不新增 V3 真机或格式承诺 |
| 普通器件/旗标/图框 | 直接 parent 的 placed ATTR 全 key | 不推断不可见文字应如何布局 |
| 多页/多板 | 仅同页关联与跨页同 ID 负控 | 多板业务模型未新增覆盖 |
| CBB / PCB | 未覆盖 | 不扩展为 CBB 或 PCB 文字合同 |
| 在线/离线 | 仅离线只读 | 不连接或写真机 |

## ⑤ 纪律与红线

零 git 写、零删除、零全量、零真机、零额外线 agent。不得复制第二套解析器、
调宽旧断言、skip/xfail、改模型凑过或格式化他人 hunk。长命令带超时，交卷前
清理自己起的进程。

## ⑥ 预算与交卷格式

一个 coder，最多 40 步或 30 分钟。交回≤1500字：diff、命令→汇总、两项变异、
恢复 SHA、未覆盖项；详细日志放 `.tmp_709d/` 或 `evidence/709d/`。主代理负责
关键 diff、独立测试/变异和真实 37 条对账。
