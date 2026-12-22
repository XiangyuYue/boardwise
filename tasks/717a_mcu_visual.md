# 717A　MCU 密脚核心的电源旗与整页视觉

## ① 前因后果

713A 的 MCU 首编成功，但保存布局仍有 VCC_3V3 缺旗 finding，且未做独立视觉。713B–G 的并联新增支路失败不得外推到原 MCU 基线。本批只补既有夹具别名，保持原 64 脚、去耦、RESET/STRAP、VBAT 和 NC 不变。

## ② 当前树状态

HEAD `60e2276da096f942b0f9ff71919ce5f0c52eb73c`，混合未提交树。基线 `.tmp_713a_draw/runs/mcu-base/candidates/cand1.layout.json` geometry `3705975c171c105595c8272fed6903e22eb836a5e1d349af34a46f66c03a42c7` 只作对照。既有 PWR-OUT 别名 PWR-VCC_3V3 仅作离线诊断，不冒充新实测。

## ③ 文件域与禁触清单

只允许新建本任务书，写 `evidence/717a_draw/` 与 `.tmp_717a_draw/`。不改生产、MCU 输入、原始布局、fixtures 或其它证据。文档由主代理按结果同步。禁止真机、bridge、daemon、git 写、删除和全量。

## ④ 交付物与验收

- compile 后 saved finding 消失，VCC_3V3 旗数量与位置正确；原网络、隐式供电脚和 NC 逐项核对，不把 NC 当漏接。
- 生成 pin audit、P44 和 4× 整页，覆盖 64 脚、去耦、RESET/STRAP/VBAT、供电与地。
- 新独立读者评估密脚文字、支路一致性、绕线/穿体/交叉、供电与信号读向、S-22，给 pass/fail。
- 主审亲自读图，机器、逐脚和视觉分别记账。

## ⑤ 纪律与红线

不改摆位、网名、阈值或 NC，不把隐式补脚隐藏，不用机器 ok 替代视觉。保留原并联支路失败与本基线证据的边界。

## ⑥ 预算与交卷格式

主代理与一名新盲读者合计最多 30 步或 20 分钟。报告实际命令、pin audit、P44、盲读原文、主审结论、未覆盖项与文档同步。

## 结果（2026-12-16）

**整页视觉 fail，未验收，生产未改。** 补 VCC_3V3 并启用 native-attr 后 saved finding 0，28 已接脚、52 未提及脚，VCC 旗 11、GND 旗 1。NC 无显式标记，R2 下拉被误读为电源支路，BOOT0_N excess 350，另有 GND excess 310。下一批做 R2/去耦地局部高清和 NC 标记复核。见 `evidence/717a_draw/REPORT.md`。
