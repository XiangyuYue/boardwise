# 竖直 pin 方向校正：根因、证据与三关状态

## 根因

700N 的 `.tmp_700n_live/takeover_profiles.py` 把宿主 pin Rotation 映射为 `0:right / 90:down / 180:left / 270:up`，与仓库核心 `_direction(tip, body)` 的 up/down 定义相反。全量审计 11 个唯一器件 profile，只有 4 行不一致：

| symbol.pin | 错误 | live tip/body 推导 |
|---|---|---|
| NMOS-TO251.3 (S) | up | down |
| NMOS-TO251.2 (D) | down | up |
| CAP-SMD-220UF.2 | up | down |
| CAP-SMD-220UF.1 | down | up |

这解释了此前 SRC 的 U 形回线与 C11 镜像导致的 VOUT 绕行；那些“姿态/路由补丁”实际在追错误的输入方向。

## 校正与证据绑定

保留 700N 原 profile，另写 `synthetic.profiles.json`：只改上述 4 个 direction 与对应 directionSource，tip/body/电气事实不变。输出 SHA-256：

`7c72e165b2158a485097d2fa04a4d6139add1a8912a65c863834dc387076caeb`

`direction-audit.json` 的 `liveEvidence` 绑定：

- Q901 原始 pin payload、SHA、primitiveId、origin、Rotation（3=270 / 1=180 / 2=90）；
- C901 原始 pin payload、SHA、primitiveId、origin、Rotation（2=270 / 1=90）；
- `evidence/700q/native-art/manifest.json` 的真实路径和 SHA。

生成脚本逐项断言：raw pin 坐标等于 profile tip，raw Rotation 经 `0:right / 90:up / 180:left / 270:down` 与 body-derived 方向一致。剩余 mismatch 为 0。独立视觉代理随后在 §8 复核闭环：5 个相关 hash 全对上，并绕开生成脚本的映射断言，直接按 manifest 的 `localSvgTip - localSvgInnerEnd` 复算，校正后 34/34 脚一致，旧 profile 恰好上述 4 脚矛盾。该实测依据不再记 unknown；其它布局判项不因此自动改变。

`.tmp_700n_live/takeover_profiles.py` 已同步修正映射，并在 `profile_from_reading` 对每个 pin 加 `_direction` 断言，防止下次再生错误 profile。Q1/C11 已用现有 live capture 离线重建验证。

## 正式 A/B

使用同一 CircuitSpec、page_box `0,0,1170,825` 和校正 profile：

| 输入 | 旧结果 | 校正后 |
|---|---|---|
| 原始 P5 | 曾有 S-11 + S-21；后续 S-21 已修 | **compile exit 0，1 candidate** |
| 追加 primary mainPath | 1 candidate，9 bends / 1442.81 | **compile exit 0，1 candidate，5 bends / 1234** |

两份 candidate 的 parts、segments、labels、powerSymbols、junctions、texts **逐层完全相同**；source presentation hash 不同。主链声明不再需要把 Q1 转成 180，rot0 已符合正确的 bottom 方向。

关键几何：

- SRC：`(170,285) → (170,280)`，**path 5 / direct 5 / excess 0**（旧 125/70/+55）；
- D3.2 → C11.1：`(985,210) → (1005,210)`，**20 直线**；VOUT 全部段合计 85/85/0（旧 108.81/60）；
- C11 `mirror=false`，Q1 `rotation=0`；
- 全页 `hard=[]`、`soft_floor=[]`、`bends=5`、`wire_length=1234`；
- 仅剩 `(1025,330.5)` 的 FB_SENSE × LED_K 一处实际交叉。

主代理正式 `draw plan`：exit 0，生成 `plan.json` / `plan.result.json`，layout=`337c3311…`，未 apply。

逐脚 `pin-audit.json`：12 parts / 14 nets / 32 应接 + 2 NC；missing/extra/unwired/wiredNc 全空，partition/names/archipelago 全 true。

## 回归测试

`tests/test_700q_direction_profiles.py` 钉住：

- 只允许上述四个方向词变化，tip/body/其它字段不变；
- 全部 32 个唯一 profile pin 行与核心几何推导一致（R0603 被 R5/R8 共用，放置页才是 34 个 pin 实例）；
- 恢复 Q1.3=up 的负控仍可见；
- SRC=5、VOUT=20、Q1 rot0、C11 非镜像、唯一反馈交叉；
- 原始与主链变体各绘图层一致。

与 statement-gap、main-path、single-group、native-art preview 同跑：**54 passed in 3.24s**。不是全量。

## 独立视觉复审

`VISUAL-REVIEW.md` 明确推翻旧项：SRC/VOUT U 形、VOUT 旗 180/0 不一致、标题栏位置未知均不再成立。primary_switch、aux_bias、output_rectifier 的几何阅读已接受；标题栏位置由原生图幅证实，器件最低点距 keep-out 为 9.5（岛块余量 0.5，仍薄）。

**overall 仍 rejected**，当前剩余：

1. R5 270、C11 90、R9 mirror、U4 90 四个精确姿态未捕获，native coverage **8/12**；
2. U4 的 REF/LED_K 同侧导致 FB_SENSE×LED_K 交叉，FB_SENSE 仍有 +9 jog；
3. U4.3 的 SEC_GND 仍 195 长 L，未就近；
4. U5 LED 对脚 30 直线 vs 35 带拐、标签分侧；
5. R9.1 与 R7.1 仅隔 5，反馈 VOUT 结点过挤；
6. GATE/COMP 的 openInterfaces 为空；
7. 岛间同名跨度与铺排仍需整体视觉处理。

## 当前裁决与下一步

**编译闸和逐脚闸通过，视觉闸仍未通过；不得 apply。** 下一步只处理反馈岛的功能关系与脚侧/接地/节距，并声明开放接口；布局稳定后再补 4 个最终姿态，重新做 12/12 native 逐岛视觉。不得回到旋转 Q1 或移动单根导线的旧补丁路线。
