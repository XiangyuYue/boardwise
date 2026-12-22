# 709C — 独立 `.esch2` 接入 CLI 通用输入分派

## ① 前因后果

709A 已证明 Boardwise 与参考独立 extractor 在同一原始页上 18/18 引脚一致；
709B 又让公共 `load_epru_text` 支持独立 `.esch2`，主审 127 passed、两项有效
变异抓红、真实样本复算一致。但 `cli.py::_load_model` 仍只认 `.enet`、KiCad、
`.epro2` 和 eprj3 文件夹，用户经 `review` 输入 `.esch2` 会得到
`unsupported input type`。本批只把 709B 的能力接到通用 CLI 输入，不改解析器、
规则、报告语义或绘制算法。

## ② 当前树状态

- HEAD：`dae4761b5efe1d0c0383d1b0a00a2eaacef28238`。
- 工作树混合未提交；709B 的 `epru_stream.py`、测试、任务书与证据必须保留。
- `src/boardwise/cli.py` 本身已有其他线未提交改动，派单前 SHA-256：
  `B48095F9572958A4AB0095DFA498EBB26DFE45A965F24E85F30F41E0B0D8B36F`。
  只允许在本任务指定的两个局部区域改 hunk，禁止格式化或恢复整文件。
- 实施前完整复制到 `.tmp_709c/backup/cli.py`；变异恢复只用 cp+SHA。

## ③ 文件域与禁触清单

允许：

- `src/boardwise/cli.py`：`SUPPORTED_SUFFIXES`（约 199–208）与 `_load_model`
  （约 586–698）的必要 hunk；
- 新建 `tests/test_709c_esch2_cli.py`；
- 本任务书、`evidence/709c/`、`.tmp_709c/`；
- 主代理验收后登记 `tasks/TASKMAP.md` 一行。

禁止：`epru_stream.py`、`schematic.py`、`eprj3.py`、`_cmd_compare`、规则引擎、
checkup/review 报告代码、fixtures、`test_doc_claims.py`、owner 清单、draw/bridge/
connector/DSH/Rust、其他线已修改测试和文档。禁止真实工程、编辑器、daemon 和
参考 exe。`cli.py` 其他 hunk 属其他线，碰了会混淆归属并可能覆盖其工作。

## ④ 交付物与验收

公开合同：

- `SUPPORTED_SUFFIXES` 增加 `.esch2`，说明它是独立 eprj3 原理图页。
- `_load_model(path, view="schematic")` 用既有 `build_project_model` 读取并返回
  `(model, None)`；`parse_stats` 原样传递。
- `view="pcb"` 必须具名 `ValueError`：独立页只有原理图、没有 PCB，不允许返回空
  模型或静默改成 schematic。
- 不改 `_cmd_compare`：它已经直接调用 `build_schematic_model`，应自然支持同一
  `.esch2` 自比；不为它复制分派。
- 旧 `.epro2`、eprj3 文件夹、KiCad、`.enet` 分支、参数顺序和退出码不变。未知
  后缀错误中的支持列表新增 `.esch2` 是唯一有意变化。

测试必须覆盖：

1. `_load_model` schematic 的器件/脚/NC 语义及 `board is None`；pcb 具名拒绝。
2. `cli.main(["review", page, "--json", ...])` 的真实离线链，退出 0/1 取决于
   findings，报告存在且stdout器件数正确；显式 `--view pcb` 退出 2。
3. `cli.main(["compare", page, "--golden", page])` 退出 0、`no differences`。
4. 既有未知后缀仍退出 2，旧 epro2/eprj3 邻域不变。新测试只用合成页，不依赖
   外部参考路径；真实参考页由主代理另行复验。

聚焦命令至少包含新测试、709B、`test_cli.py`、`test_compare.py`、
`test_038_eprj3.py`、`test_038f5_eprj3_tierb.py`、`test_038p1_eprj3_multi_guards.py`
及 `test_020_parse_drops.py`，pytest 用 `--basetemp=.tmp_pt_709c`，不跑全量。

至少两项变异先红：删除/绕开 `.esch2` 分派；让 pcb 视图落空模型或错误走
`load_epro2_source`。恢复后 SHA 与备份一致，主代理独立复验。

兼容矩阵：

| 维度 | 本批覆盖 | 不得声称 |
|---|---|---|
| 独立 `.esch2` | review/compare/_load_model 的合成页 + 主代理真实样本 | 不支持独立多页，不宣称任意页/全样本 |
| `.epro2` / eprj3 文件夹 | 既有聚焦回归 | 不改解析、身份、报告或 verdict |
| `.eprj2` / KiCad / enet | 既有分派不变；本批不新增实测 | 不借新后缀宣称兼容扩大 |
| schematic / pcb | 仅 schematic；pcb 具名拒绝 | 不把空 PCB 当成功 |
| 在线 / 离线 | 仅离线 CLI | 不连接或写真机 |
| 单/多板、CBB | 单页隐式单板；多页拒绝沿用 709B | 多板/CBB 未覆盖 |
| DSH | 无新命令、工具或 JSON | 不需要插件工具面变更，不声称另做 DSH 验收 |

## ⑤ 纪律与红线

零 git 写、零删除、零全量、零真机、零额外线 agent。不得恢复或格式化 `cli.py`，
不得调宽旧断言、skip/xfail、复制解析器或为通过修改规则结论。长命令带超时，
交卷前清理自己起的进程。

## ⑥ 预算与交卷格式

一个 coder，最多 40 步或 30 分钟。交回≤1500字，列 diff hunk、命令→汇总行、
两项变异读数、备份/恢复 SHA、未覆盖项；详细日志放 `.tmp_709c/` 或
`evidence/709c/`。主代理负责关键 diff、独立测试/变异及真实参考页 review/compare。
