# 711K — COMPONENT Unique ID 保真

## ① 前因后果

参考模块④ 的 demo01 中，6 个真实器件各有 `Unique ID=gge1…gge6`，而
`Component.uid` 是符号 UUID，不是该属性。当前 `Component.props` 没有保留它，
无法做页内身份对账。本批只在 `schematic.py` 增加保真，不改 uid、网表或模型
其它字段。

## ② 当前树状态

- HEAD：`dae4761b5efe1d0c0383d1b0a00a2eaacef28238`，混合未提交树。
- `schematic.py` SHA：`A3C2D9889CACBE1E73653C5B8269C182E098DC2F89D307AB7AD1098F0EA75520`，
  已备份至 `.tmp_711k/backup/`。

## ③ 文件域与禁触清单

允许：`src/boardwise/parsers/schematic.py`、新建 `tests/test_711k_unique_id.py`、
本任务书、`evidence/711k/`、`.tmp_711k/`；主代理验收后登记 TASKMAP。

禁止：core/model、core/changeplan、cli/draw/review/bridge/connector/DSH、fixtures、
test_doc_claims、owner、其他线测试和文档、真机/daemon。不得把 Unique ID 当
Symbol uuid、Component.uid 或网络名。

## ④ 交付物与验收

- 在 `_fill_board_model` 的组件构造处，若 `inst.attrs["Unique ID"]` 非空，
  原样写入 `component.props["unique_id"]`；缺省不产生该键，不补默认值。
- 不改变 `Component.uid`（仍符号 UUID）、designator、pin/net、footprint 或其它 props。
- 真实 demo01 验收：`U1/C1/C2/R1/LED1/J1 ↔ gge1…gge6`，恰好 6 个器件；旗标/图框
  无该键。位号顺序不是声明顺序（J1 最后为 gge6），不得按 ticket 推断。
- 合成负例：缺 Unique ID 无该键；非空 Unique ID 原样保留；`uid` 仍为符号 UUID。
- 聚焦 709D/E、710A/B、711G 与 parser 邻域，basetemp `.tmp_pt_711k`，不跑全量。
- 至少一项变异先红：忽略 Unique ID 或错误复制为 uid。恢复 cp+SHA。

## ⑤ 纪律与红线

零 git 写、零删除、零全量、零真机、零额外线 agent。不得把 Unique ID 当位号、
符号 uuid 或网络名，不得改旧断言/skip/xfail、复制 parser、格式化他人 hunk。
一个 coder 最多 40 步/30 分钟，交回≤1200字：diff、命令→汇总、变异读数、恢复 SHA、
未覆盖；主代理独立复验。

## 主审结果

指定范围通过：真实 demo01 六件 Unique ID 全对，6 新测试、217 邻域通过；
忽略与符号 UUID 误写两项变异均 4 failed/2 passed 并 cp+SHA 恢复。
未覆盖多页/多板、全量、真机与渲染，未提交/未发布。
