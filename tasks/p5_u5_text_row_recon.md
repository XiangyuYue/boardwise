# P5 桥岛：U5 位号与 LED_A 名字行的离线复现

## 问题与范围

[700AG](../evidence/700ag/MAIN-REVIEW.md) 留下两条整页 `text-overlap`。两条都指向桥岛 U5，不是反馈岛的 U4。问题是：哪条来自为标签预留的位置，哪条来自预览实际绘制的名字行？修复前必须能独立触发两者。这个批次只复现，不修改布局、网表、检查器或公开工具，也不交付图纸。

## 基线和写入边界

- 主仓 `main@4fc3eeb`，另一个前场正在修改 `moveblock`、`agentadjusted`、`svgpreview`、`cli` 及资产台账。只读该工作树和 700AG 原始产物，不运行会覆写旧证据的 700AG 主脚本。
- 输入是 700AG 最终离线 after-proof（SHA-256 `c4d521ca92f9d7965403f7b86e9bae690d47c5df01050d844fba26fa4af891c1`）、绑定的 after-input 和原诊断 SVG。复用 `LayoutPlan`、生产 `readability` 和 `svgpreview`，不另造检查器。
- 仅本任务书、`evidence/p5-u5-row-recon/`、独立 `.tmp_p5_u5_row_recon/`、按批次命名的 pytest 临时目录及进度摘要可写。不改 700AG、生产源码、既有测试和夹具；不启 daemon、不做真机作业、git 写、移动或删除。

## 验收

1. 原始 layout 按生产口径重算；逐条点出 U5、同岛 LED_A 的静态预留、实际承载导线及其名字行。区分本地那一个名字和另一岛同名行。直接从已存 SVG 独立核对；模型文字框相交不等于字形油墨逐像素相交。
2. 在内存中的独立副本只平移 U5 的 `reference` 行，构成「仅预留命中」「仅承载行命中」反例；对原始对象、引脚分区、其它文字/标签/导线做不变性核对。反例不是可下发的文字移动计划。不得修改 LED_A 或用第二套宽松几何尺宣称通过。
3. 独立反验：让探针错认承载/预留，或错把两个命中当两次印字时，关键断言应失败。变异限定在隔离副本或进程内，不在另一前场的生产文件上短暂改码。
4. 聚焦邻域仅 `tests/test_540_cli_draw.py`、`tests/test_svgpreview_label_carrier.py`、`tests/test_svgpreview_native_text.py`（`-n 0 --dist loadfile --basetemp=.tmp_pt_p5_u5_row_recon`）。本批不跑全量。报告写实际基线、反例、相关几何与渲染证据、地图/真机边界和下一步；不把局部诊断写成整页通过。
