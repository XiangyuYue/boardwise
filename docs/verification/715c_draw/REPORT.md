# 715C — 真实 LDO3 离线视觉与保存证据复核

## 结论

**离线视觉 fail，未验收，不端图。** 生产源码未改。715A 的生产 compile 与逐脚回验仍成立，但不能据此推断图面可读或保存证据全空。

## 渲染与主审

- 使用 `LayoutPlan.load`、生产 `svgpreview` 和 Qt，整页 SVG 为 `candidate.svg`，加载 Arial 后图片为 `candidate-font.png`。
- 初次 `candidate.png` 因缺字体出现方框，未用于视觉判断，保留作失败证据。Qt 还经历一次 `QGuiApplication` 缺失崩溃和不存在的 `arialz.ttf` 拒绝，分别修正为显式 QGuiApplication 与实际存在的 `arialbi.ttf`。
- 匿名电路裁图 `candidate-circuit.png` 已隐藏页外诊断文字，色卡 `check.png` 由独立读者正确读出红方块、绿圆、蓝三角。主审实际看到 C1、U1、C2、R1、IN/OUT/GND 和 GND 旗，未见方框、穿体或跨网交叉。

## P44 与保存证据

| 项 | 实测 | 结论 |
|---|---|---|
| P1 | C1→U1.3 = 105，C2→U1.2 = 105；输入/输出功能组可由网表复核 | 距离只是诊断，未验收 |
| P2 | GND 旗 1；VCC_5V、VCC_3V3 旗均 0 | **失败** |
| P3 | 7 段，最大 `path-direct = 20`；VCC_5V 直线 90/90 | 数值不代替目检，GND/IN 视觉歧义未决 |
| P4 | 原点跨度 370 × 20 | 只是诊断，未验收 |

`LayoutEvidence.verdict=pass` 仅由 hard_violations 为空派生。保存的 `grammarFindings` 有两条：VCC_5V 与 VCC_3V3 均缺电源旗。`readability.check` 未注入 `grammar_checker` 时返回空 grammar 列表（`readability.py:958-966`），不能替代保存证据。`verify_real.py` 已补充记录 `saved_grammar_findings`，不覆盖旧 JSON。

逐脚回验仍为 9/9、三组导体，hard/grammar checker 返回均为空。它们与 P2、视觉 fail 分别记账。

## 独立盲读与校正

独立代理 `ldo-visual-blind` 只读色卡和匿名裁图，原文完整保存在 `blind_reply.txt`。结论为 **fail**：

- 两条电源轨的名称与电压不能仅凭图面确认，器件值 `3.3V 1A LDO` 不是网标，C1 的 16V 是耐压不是轨压。
- 输入来源和外部输出去向不清；本地 R1 负载在图，但外部端口没有标识。
- 读者把 U1 的 GND/IN 脚号读反。源 profile 与网表实际是 **U1.1=GND、U1.3=IN**，该误读本身也是图面歧义证据，不能把盲读其它描述当作正确网表。
- 左侧 GND 钩线与 IN 线是否相接被判未决。网表证明没有短接，但单次图面阅读仍有歧义。
- 文字可读，脚轴先直出和同类支路大体可辨，未见穿体或确认的跨网交叉；这些局部优点不抵消上述失败。

主审与盲读结论一致：**不通过**。失败图与原文保留，不修改线、文字或门槛来换取通过。

## 下一步最小动作

先取得有依据的 VCC_5V 与 VCC_3V3 电源旗 profile 或重新裁决电源轨表达，不能用未实测的合成旗冒充真实库。随后重编并复核两条 saved finding、输入来源、输出去向及 GND/IN 视觉歧义，再做独立盲读。真机原生视觉未授权、未执行。

## 执行与文档

主代理负责渲染、P44、保存证据复核和文档同步，一名独立代理完成盲读。未新增生产 diff，未跑全量、真机、bridge 或 daemon。文档与声明钉同步 roadmap、TASKMAP、SCHEDULE、handoff、draw-line、draw-agent-assets、docs/draw.md、任务书及 `tests/test_doc_claims.py`。715A 勘误见 `../715a_draw/ADDENDUM-715C.md`。声明钉 `focused-a318e68f0a` 为 **97 passed in 5.63s**。
