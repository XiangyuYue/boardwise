# 717K-K5 主代理验收：机器证据完成，视觉五臂判废

## 裁决

**K5 停止/未验收。** 局部回退审计、P44、渲染和 33 项聚焦测试均完成，但独立盲读判 t0/t1/t2a/t2b/t3 全部 FAIL。机器绿不能覆盖视觉拒因，本批不端图、不改生产凑过、不进入下一处修补。

生产 SHA-256 保持 `047CDFCD78CA6D241D21218BEE84729DE966948E8C9D8317DF8B2FED8A2A00FE`；K1–K4 证据未改。

## 机器证据

- 五臂 `_try_local_seat_retry` 与 `_local_seat_retry_targets` 均 0 调用，LabelFallback 各入口均 0，结论 not-triggered；不做 M5，不宣称局部回退覆盖。
- 13 个候选的 P1/P2/P3/P4 全部独立重算。P3 全 segment excess=0；P4 span 分别为 `[255,140]`、`[255,110]`、`[255,90]`。
- P2 负控 rotation/mirror/symbolHash 均被识别；P3 人工折返 excess 0→40；P4 整页平移不变、人工原点才改变。
- 主重放使用系统 Python314 的 PyQt6 渲染；随后 `focused-61a4a1afbb` 为 **33 passed in 30.07s**，L1 focused passed。日志 `k5-main-replay.log`、`k5-main-focused.log`。

测试审查时另修正两处：候选总数不再写死为 13；`baseline.testSha256` 不再绕回参与新旧 review 比较。13 只作为本次实测计数，P44 公式和全部负控未放宽。

## 独立视觉：五臂全部 FAIL

独立读者只看五张诊断 PNG、LayoutPlan 与原输入，未读取实现报告或推理。主代理也亲看了五张图。共同拒因：

1. **HOST_OUT 无可见连接载体**：J1.2 与远处标签之间是空白，Plan 也无 HOST_OUT segment；离线 delivery stub 合同不能冒充图面连接。
2. **GND 旗形不一致**：J1.1 为 180°，其余三旗为 0°；P44 已提前显示，但视觉裁决独立成立。
3. **R2/C1 地端与旗标错位 20 单位**，同类并联支路未等形对齐。

逐臂补充：T0/T1 的 OUT 无网络名，R1.2/R2.1 脚尖急横折、C1.1 反向短回行，违反 S-22；T2a/T2b 的小蓝标在整页预览中无法可靠辨认，不能确认三处同名关系，不把预览模糊写成字体缺字；T3 的 OUT 三处相对可辨且短桩朝外，但 HOST_OUT 与 GND/支路问题仍足以判废。

完整独立证据在 `blind-visual.md`，五张 PNG 与 manifest 均保留作失败证据，不删除、不交付。

## 拓扑语义勘误

源网表证明：R1 是 VIN→OUT 串联件，C2 是 VIN→GND 输入旁路；R2 与 C1 才是 OUT→GND 并联支路。旧文案“R1/C2 为 VIN→OUT 并联”错误，已写 `ERRATUM-K5-TOPOLOGY.md`。不改网表、不反改功能归属。

## 停止与下一步最小动作

下一批只侦察 **HOST_OUT 的离线可见载体**：明确现有 `drawapply._label_stub_candidates`、LayoutPlan 与 svgpreview 的关系，先给决定行、三种最小改动与预测，不手写坐标/LayoutPlan，不另起布局器。HOST_OUT 通过独立视觉后，GND 混向、R2/C1 对齐和 T0/T1 S-22 等拒因必须分别分批处理，不得一批混修。

实现与渲染由 1 个子代理完成，独立视觉由另一个盲读上下文完成；主代理负责指标/diff 审查、重放、亲看图与停止交接。主代理本批约 35 个模型步骤，未接近 60 步停止线。无后台进程遗留，原生/真机/全量未做。
