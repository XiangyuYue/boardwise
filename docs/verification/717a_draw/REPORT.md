# 717A — MCU 密脚核心的电源旗与整页视觉复核

## 结论

**整页视觉 fail，未验收，不端图。** 生产未改。补齐 VCC_3V3 并启用 native-attr 后，编译、保存 finding 和逐脚检查通过，但 NC 无显式标记、R2 下拉关系及 BOOT0/GND 长绕线仍不能可靠阅读。

## 编译与声明变化

- 原输入补 `PWR-VCC_3V3` 夹具别名后，C1.2 的 100nF 值行覆盖脚尖，8 个变体全拒。该拒因不能被 compile 的其它旧候选掩盖。
- 仅将声明改为 `textPlacement: native-attr`，允许编译器移动文字而不改器件摆位，重编得到 1 候选，saved finding 为 0，checker hard/grammar 为空。
- 夹具别名不是新真机实测，原生文字移动不是器件位置调整。生产与原始输入未改。

## 逐脚与 P44

- pin audit：profile 共 80 个脚位，声明连接 26，隐式 GND=U1.63、VCC_3V3=U1.64，**28 已接脚、52 NC**。NC 的 singleton 和无额外网名均核对，未把 NC 当漏接。
- P1：R1.2→U1.7 = 135，R2.2→U1.12 = 315，仅为诊断距离。
- P2：VCC_3V3 旗 **11**、GND 旗 **1**。
- P3：BOOT0_N 路径 645、端点直线 295，**excess 350**；另有 GND 段 excess 310。
- P4：原点跨度 390 × 130。

## 独立盲读与校正

独立代理 `mcu-visual-blind` 的原文在 `blind_reply.txt`，整页 fail：

- 64 脚编号可读、无压字，R1 复位上拉可辨，多枚 VCC 旗不是多路独立电源。
- 大量 NC 只有裸脚，未见显式 NC 叉号，无法仅凭图区分故意 NC 与漏画连线。
- R2 上端在视觉上像接 VCC，未呈现可确认的 BOOT0_N 下拉；BOOT0_N 与去耦公共地回流在缩略图下不能连续核对。
- C1–C5 的去耦组可认，但各地端与每颗 VDD 的对应关系未闭合。

源网表证明 R2.1=BOOT0_N、R2.2=GND，R2 确实是下拉；但复核者未能从图面读出，不能据此把视觉误读写成通过。BOOT0_N 的绕行是 645 而非直接 295，问题不止“没有连线”。

主审实际读取整页，确认密脚编号和 R1 上拉清楚，但 R2 与长回线附近旗标密集，无法要求读者靠网表想象连接。各脚首段先沿轴线直出，S-22 可接受，不能抵消 NC 与回流表达缺口。

## 下一步最小动作

下一批只做 R2、BOOT0_N 与去耦公共地的局部高清复核，判断哪些仍属预览不足，哪些需要长网标签或布局调整；同时评估 NC 显式标记，禁止通过隐藏 NC 或删字冒充通过。

## 执行与文档

主代理负责补旗、native-attr 对照、pin audit、P44 和主审，一名新独立代理完成盲读。未跑全量、真机、bridge、daemon、提交或发布。文档同步 roadmap、TASKMAP、SCHEDULE、handoff、draw-line、draw-agent-assets、docs/draw.md、任务书与 `tests/test_doc_claims.py`。声明钉 `focused-fd8eb2d62e` 为 **103 passed in 4.23s**。
