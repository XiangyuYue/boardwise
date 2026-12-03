# 702：`Convert to PCB=no` 不得报成 PCB 缺件

## ① 前因后果

外部 DSH Session（session-d484…）首轮出现 65 条 `pcb-footprint-consistency` ERROR，随后逐颗核对发现 65 颗全部带 `Convert to PCB = "False"`。这些器件按设计不进入 PCB，不是同步缺失。当前 `rules/pcb/footprint.py` 将 `sch_components` 全部纳入 `sch_refs - pcb_refs`，没有消费该声明。岳要求修复。

## ② 当前树与基线

- HEAD `4509eb8`，主仓混合工作树；700 系绘制线改动禁碰。
- 本批只改 `src/boardwise/rules/pcb/footprint.py`、新增 `tests/test_702_convert_to_pcb.py`、本任务书与 `.tmp_702/` / `.tmp_pt_702/`。
- 封装尺寸/焊盘数/封装族、同名几何变体、反向“PCB 有而原理图没有”、板链 INFO 与 summary 其他计数保持原样。

## ③ 公开合同

- 仅当原理图组件 `props["Convert to PCB"]` 是布尔 `False`，或字符串 trim+casefold 后为 `false` / `no` 时，认定工程师显式声明不进 PCB。
- 这些器件从“原理图有、PCB 未摆”的 ERROR 候选中排除；`None`、空串、其他字符串、`True` 均不豁免。
- 反向缺失、逐件对账与同名封装几何规则不变。
- summary 增加 `notForPcb` 计数（只加字段，不改 `unplaced` 原义），已有 summary 文本若渲染该计数则同步；不得把 65 颗从报告中无痕抹掉。
- 多板只作用于对应原理图板，不跨板。

## ④ 测试与 negative control

至少覆盖：字符串 False 的 65 颗形态不产 ERROR；布尔 False；`no` 大小写与空白；`None`、空串、`true`、未知值仍报；反向缺失不变；同位号跨板不串；summary 的 notForPcb 与 unplaced 各自正确；既有 151/040b/038 邻域不回归。

主代理至少两处变异：去掉声明过滤、把未知值也豁免，均必须先红后 cp+SHA 恢复。聚焦运行新测试、footprint/conn/多板邻域、owner/layer/doc-claims，不跑全量。

## ⑤ 纪律

禁改绘制线、fixtures、真实工程、其他在途 hunks；零 git 写、零删除、零部署；不改严重度以外任何规则，不拿真机截图代替机器测试。兼容：`.epro2` 普通器件与多板 fake 覆盖；V3 宿主不支持政策不变；`.eprj2/.eprj3` parser 未改，不新增实测；CBB 内部不扩展。

## ⑥ 预算与交卷

一个 coder，≤40 步/30 分钟，≤1500 字；实测命令→汇总、变异恢复 SHA、未覆盖项。主代理独立复核 diff 和变异。未验收不得写完成。

## ⑦ 702B：shared parser 保留实例声明（集成锁）

首批复核发现规则输入在真实 `.epro2` 上不存在：`parsers/schematic.py` 构造 `Component` 后只复制固定 props，实例 ATTR 的 `Convert to PCB` 被丢弃。规则修复若停在这里，对本次真实导出无效。

- 公开合同：仅当实例 ATTR 含 `Convert to PCB` 时，原值写入 `component.props["Convert to PCB"]`；缺键不造键、不造默认值，其他 ATTR 不复制，身份解析与 props 既有键优先级不变。
- 两个消费者：`declares_not_for_pcb` 能消费真实 parser 输出；`classify_part` / 既有身份 props 读数不变。negative control：缺键组件 props 与旧行为一致，未知值不被误判为 no。
- 文件域仅 `parsers/schematic.py`、既有 702 测试与 shared 邻域测试；遵守 `tasks/shared-platform.md`，不改 net/group/edge/digest、report 其他字段或绘制输出。真实容器/多板/CBB 未覆盖不得声称兼容完成。
