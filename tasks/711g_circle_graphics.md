# 711G — SYMBOL CIRCLE 图元只读保真

## ① 前因后果

709E 的 `collect_symbol_graphics` 已保真 RECT/POLY，但 CIRCLE 只进入
`SymbolDetail.body` 的合并 bbox，圆心/半径没有逐图元只读投影。参考 demo01 无
CIRCLE 样本，因此本批只以合成记录验收，不宣称真实样本或原生渲染。

## ② 当前树状态

- HEAD：`dae4761b5efe1d0c0383d1b0a00a2eaacef28238`，混合未提交树。
- `schematic.py` SHA：`EA12D57B4FEA1CCD3EC6079F5A170084E530BA8CFC763ED02F5ADC39F5A7A9F2`，
  已备份至 `.tmp_711g/backup/`。
- 既有 709E/710A/B 聚焦回归以当前生产为准，不重跑无变化全量。

## ③ 文件域与禁触清单

允许：`src/boardwise/parsers/schematic.py`、新建
`tests/test_711g_circle_graphics.py`、本任务书、`evidence/711g/`、`.tmp_711g/`；
主代理验收后登记 TASKMAP。

禁止：SymbolDetail/BoardModel/JSON/geometry_hash、svgpreview/textmetrics/draw、
epru_stream/eprj3/cli/elibz、fixtures、test_doc_claims、owner、其他线测试和文档、
真机/daemon。不得新增第二套图元解析器。

## ④ 交付物与验收

- `SymbolGraphic` 新增可选 `radius`（默认 None，旧构造不变），CIRCLE 时
  `kind="circle"`、`points=((centerX, centerY),)`、`radius=原半径`。
- 圆心 x 规范化、y 恰好一次取反；半径不取反，非法值原样保留。保留
  document/record/source order/重复项，页级 CIRCLE 排除。
- 新测试覆盖圆心/半径、malformed、重复 UUID 文档、页圆排除、frozen、旧 RECT/POLY
  不变及 `SymbolDetail.body` 不变。
- 聚焦 709E/710A/B 与 parser 邻域，basetemp `.tmp_pt_711g`，不跑全量。
- 至少两项变异先红：忽略 CIRCLE；圆心 Y 不取反或半径取反。恢复 cp+SHA。

## ⑤ 纪律与交卷

零 git 写、零删除、零全量、零真机、零额外线 agent。不得改旧断言、skip/xfail、
复制 parser、格式化他人 hunk。一个 coder 最多 40 步/30 分钟，交回≤1200字：
diff、命令→汇总、变异读数、恢复 SHA、未覆盖；主代理独立复验。
