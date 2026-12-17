# 700AG 主代理验收：文字证据链已修，反馈岛通过，整页基线未清

日期：2026-12-04。

## 结论分层

- **生产能力（离线）通过本批聚焦验收**：v2 目标姿态可只补 before 缺失且有测量的 reference/value；preview 与 readability 共用 measured `pin_rows`，部分校准不删通用脚号。
- **P5 反馈岛独立视觉通过**：U4/R7/R8 位号和值可读，LED_K 无叠印，w28 无折返，J1/J2 正确，只有一处不可避免的无结点 90° 交叉。
- **整页仍未交付**：proof 被 U5 的两条基线文字冲突拒绝。它们不是 U4 的新成果或新缺陷，也不能写成“此前已经登记”——before 的旧 evidence 是空，当前重算才使冲突显形。native/live/apply/readback 未验收。

## 1. 校准来源，不是手填坐标

`evidence/700ag/calibrated.profiles.json` 从既有 `visual.profiles.json` 与 native SVG 派生。`.tmp_700ag/calibrate_profiles.py` 逐脚计算 native text x/y 与 pin 圆点的差值，并检查同符号各脚一致：

- U4 name offset `(13.7,-5.915)`、number offset `(9.5,-0.915)`，三脚均有 name+number；
- R0603 / RES-TH-17K8 的 native 捕获没有 pin 文本，明确记 `unavailable-no-pin-text-in-native-capture`，不编造；
- profile 共 17 份，全部通过 `SymbolProfile.from_dict`；输出 SHA-256 `D13AF0051C327D8DBF0C43D78DAE69F513CE6EDA626EFD44C086155935567643`。

静态 `LayoutLabel.bbox` 与 carrier 的名字行是不同合同，不能把预留盒当成实际 carrier 位置。真正的根因还包括 preview 用通用 `tip+(4,-3)` 画脚号，而 native U4 已有测量偏移。

## 2. 生产修改与聚焦验证

- `agentadjusted._target_text_rows`：只在单行 v2 re-orientation 中，按目标 origin/pose、profile 与 CircuitSpec value 调 `symbol_rows`；无测量/缺 profile/缺 circuit part 不生成。
- `layout_after_move(target_texts=...)`：可选，缺省不变；只补 before 缺失 kind，已有文字不替换，非 v2 显式传行具名拒绝；proof 可从同一 input 重算。
- `svgpreview`：measured pinNumber 才替代通用脚号；pinName-only 仍保留通用 number；无校准 profile 的 SVG 字节不变。

生产 SHA：

- moveblock `6217BA657B417623FBE07CAD476706AA668CE88943A6A9FA67599AB8A57DAB73`
- agentadjusted `8DB39FD33D2E6EF8F05333135357119360508B14FD876F9C8227C60F1B492CB1`
- svgpreview `0D3E2AD25C12717D7FFB27AC760E690F68D3BE9C9BEC413B065476441C7D9522`

最终合并聚焦测试：`178 passed in 5.14s`（恢复后，basetemp `.tmp_pt_700ag_main_restored`）。文档与证据声明钉：`66 passed in 5.47s`。

主代理真实树变异，均先红后 `cp`+SHA 恢复：

| 变异 | 红读数 | 证明 |
|---|---|---|
| `_target_text_rows` 不生成测量行 | `2 failed, 9 passed` | 目标 value 缺失可检出 |
| missing-kind 过滤失效 | `3 failed, 8 passed` | 重复位号被 text-overlap 抓出 |
| measured number 仍打印通用 number | `1 failed, 10 passed` | 重复脚号可检出；name-only 不删 number |

## 3. P5 最终候选的机器事实

最终 U4 位移 `(55,-95)`，目标 origin `(1075,295)`，l10 始终 `keep@(990,305)`。

- w24 `(1020,300)→(985,300)→(985,335)→(965,335)`；
- w25 `(985,335)→(1065,335)`；
- w28 `(1020,290)→(1010,290)→(1010,305)→(990,305)`，首段左 10，最长水平段 20，x/y 单调，无折返；
- w23 `(1130,295)→(1150,295)→(1150,335)→(1135,335)`，接既有 w27 的 J2；
- J1=`FB_SENSE@(985,335)`，图与 afterLayout 均有声明；
- 唯一交叉 `(1010,300)`：seg24 横段内部 × seg28 竖段内部，非顶点、无结点、无共线；绕开会增加弯折并进入 LED_K 文字盒，因此独立视觉认定为不可避免。

32 required + 2 NC、missing/extra/unwired/wiredNc/pinsNotInSpec 全空、partitionEqual=true；softFloor/collinear 为空；16 条 before 文字逐字保留，仅新增 U4 reference/value 两条；12 个 labels 全同。

证据哈希：

- run script `281C4AFAB86168864092D79C229E16EDFE612354FC14E0550C917408C1E17EF3`
- plan `BE4C2AD6F50FD84771D1DA46BAB9D21A12AD395FF0A442BDC348DF3F84EBBBDD`
- after-proof `C4D521CA92F9D7965403F7B86E9BAE690D47C5DF01050D844FBA26FA4AF891C1`
- result `35E3D6B48815F7875E40F621DA56D56F86164C9A272241BF0055181CC0C52BF0`

## 4. 独立视觉与基线边界

独立报告：`evidence/700ag/independent-visual/VERDICT.md`，SHA `DCBA89646DA00DC738E6C39D9F327EB5A5023753F4152197196DB4A1B297DA90`，结论为 **`反馈岛视觉通过（整页基线未清）`**。主代理另看反馈图与 LED_K 近景，确认无叠印、无竖排、无折返，交叉处没有结点圆点。

整页 proof 仍拒的两条：

1. `texts[2] 'U5'[580,295,589.136,305]` vs `labels[3] 'LED_A'[588,295,610.646,305]`；
2. 同一 U5 位号 vs `segments[5]` 名字行 `[570,300,592.646,310]`。

它们 before/after 逐字相同，U4/R7/R8/LED_K/SEC_GND 局部 hard 为 0。其它基线事项也单列：R9/R7 号码排成“11”、U5 未校准 pin2 与 LED_K 的重叠、SS310 文字盒 y=190 零余量、SEC_GND 文字 before 已到 x=1171.41。不得趁本批改其它岛来掩盖。

独立报告还指出：A1 在已红页面上与真实 verifyRefusal 同文，不能单独证明篡改被识别；绿色合成 proof 的 verify 负例在测试里另行覆盖，不能用这张红页面冒充强负控。P44 四条、native art、live/apply/readback、活页 draw lint 均未覆盖。

## 5. 下一步最小动作

后续若另起基线小批，应先区分 LayoutLabel 静态预留盒与真实 carrier 名字行，再决定 U5/LED_A 的合法局部调整；不得移动或删除 LED_A 标签来遮线，不得修改本次已通过的反馈岛。**用户已选择先停在反馈岛结果**，本批不展开 U5，700AG 只交“反馈岛通过、整页未清”，不交整页完成。

本批使用两个子代理：一个实现文字证据链，一个独立视觉/复算；主代理完成校准、关键 diff、三项变异、P5 三轮几何验证和近景复核。未连接 daemon/EDA，未 apply/save，未 git 写、删除、移动或发布；未跑全量四线（本批不是发布验收）。
