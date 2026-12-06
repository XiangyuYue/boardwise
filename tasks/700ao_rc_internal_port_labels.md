# 700AO：单模块页内部网误发 port 标签与 RC 引脚直出

## 来源

700AN 已把页级跨岛 `mainPath` 整线例外退役。用修正后的单一 `rc-sample` module 重编
VIN→R1→FILT→R2→SENSE→R3→GND、C1 附着 FILT 的电路，机器编译出两张 `ok=True`、
`findings=0` 候选；独立验收逐脚 8/8 连通、跨模块导体 0，但两张都在视觉关判废。
本批只登记可复现缺口，不在 700AN 规则批里顺手改布局算法。

## 证据与判废原因

- 输入：`evidence/700an/rc-single.circuit.json`、`rc-single.presentation.json`。
- 候选：`evidence/700an/rc-compiled-local-gnd/cand1.page.json` / `cand2.page.json`。
- 图：`evidence/700an/rc-local-gnd-cand1.png` / `rc-local-gnd-cand2.png`。
- 独立报告：`evidence/700an/VISUAL-REVIEW.md`。

cand1：FILT 有 90 单位无去向标签桩；C1 附件出现 700/705 双结点和 5 单位平行段；
C1.2 首段不沿脚尖轴，GND 回流 55/25 且旗向不一致。cand2：FILT 穿过 C1.1 后仍向右 30
到断头标签，C1.1 不是导线端点且无直出；它只有这两类主要缺陷，是下一批的唯一修改基座，
不是已接受候选。

## 下一批完成条件

1. 先定位单模块页为何给未声明 `portRole` 的 FILT 内部网生成 port 标签/桩；修 owner，
   不通过手删标签、手改线段或隐藏文字凑过。
2. cand2 基座上：FILT 收在 C1.1 真实连接点，C1 两脚沿自身轴先直出；GND 两本地旗同向、
   等桩；8/8 分区不变；无断头标签、无多余拐点。
3. 新回归必须覆盖“单 module + 内部非 port 网”，并在指定变异下先红；保留普通显式 port
   与 700AN 跨岛零铜 negative control。
4. 重编后机器、逐脚、独立视觉三关重验；任何一关缺失都不得 apply。真机只可在独立视觉
   accepted 后于 TEST V4 新建页，旧废页不自行删除。

状态：规划，未开工。全量与真机不是本挖洞批的验收替代品。
