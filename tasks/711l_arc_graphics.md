# 711L — SYMBOL ARC 图元只读保真

## ① 前因后果

`collect_symbol_graphics` 已覆盖 RECT/POLY/CIRCLE，但 ARC 没有只读投影。真实
`CKCS4030-4.7UH_M.json` 有 4 条 ARC，字段为 start/refer/end 三组坐标，可用
`kind="symbol"` JSON 直接对账。不得把 refer 当圆心或补造半径。

## ② 当前树状态

- HEAD：`dae4761b5efe1d0c0383d1b0a00a2eaacef28238`，混合未提交树。
- `schematic.py` SHA：`69E27BBC006D43B4E611A0170F6F7178EB9CC776FE12F6A88FC1DA7F7F944CC1`，
  已备份至 `.tmp_711l/backup/`。

## ③ 文件域与禁触清单

允许：`src/boardwise/parsers/schematic.py`、新建 `tests/test_711l_arc_graphics.py`、
本任务书、`evidence/711l/`、`.tmp_711l/`；主代理验收后登记 TASKMAP。

禁止：core/layoutplan/svgpreview/draw/changeplan/cli/elibz/schema/owner/fixtures/
test_doc_claims、其他线测试和文档、真机/daemon。不得把 refer 当圆心、补半径或
新增第二套图元解析器。

## ④ 交付物与验收

- ARC 时 `kind="arc"`，`points=((startX,startY),(referX,referY),(endX,endY))`，
  全部 Y 恰好一次取反；`radius=None`、`closed=None`。malformed 坐标原样保留，
  document/record/source order/重复项保留，页级/FOOTPRINT ARC 排除。
- `SymbolDetail.body` 仍按原 RECT/POLY/CIRCLE 合并，不能借 ARC 改变 bbox 或 hash。
- 真实 `CKCS4030-4.7UH_M.json` 逐条核对 4 条 ARC 的三点与源一致；合成负例验证
  非法坐标与页级排除。
- 聚焦 711G/711K、709E/710A/B 与 parser 邻域，basetemp `.tmp_pt_711l`，不跑全量。
- 至少两项变异先红：忽略 ARC；start/refer/end 任一 Y 不取反。恢复 cp+SHA。

## ⑤ 纪律与红线

零 git 写、零删除、零全量、零真机、零额外线 agent。不得把 refer 当圆心、补半径、
复制 parser、改旧断言/skip/xfail、格式化他人 hunk。一个 coder 最多 40 步/30 分钟，
交回≤1200字：diff、命令→汇总、变异读数、恢复 SHA、未覆盖；主代理独立复验。

## 主审结果

指定范围通过：真实 CKCS 四条 ARC 三点全对，10 新测试、193 邻域通过；
忽略 ARC 与 referY 变异分别 7 failed/3 passed、3 failed/7 passed 并 cp+SHA 恢复。
未做画布渲染，未提交/未发布。
