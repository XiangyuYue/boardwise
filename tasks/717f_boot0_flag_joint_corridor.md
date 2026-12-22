# 717F　BOOT0_N 标签与 C5.1 旗标的联合通道选位

## ① 前因后果

717E 给 BOOT0_N 增加 localLabelObligations 后，default、reserved-auto、reserved-straight 三种声明均在 C5.1 的 VCC_3V3 旗处 0 候选、7 变体拒绝。不能再切 stub 参数。717C 已修 R2/C5 可视贴线，必须保留；本批要定位并修复标签与旗标的真实通道冲突。

## ② 当前树状态

HEAD `60e2276da096f942b0f9ff71919ce5f0c52eb73c`，混合未提交树。生产 SHA `87CEFEB8DF891257CE8379C8F957E7A0DD4E5076CDBDADD8C492837083199A2A`。717C geometry `c9881569243896814814a2f32560241da53445396d61794cd3b6638964960045`；717E 失败矩阵在 `evidence/717e_draw/declaration-review.json`。显式 NC=0，52 为未提及脚。

## ③ 文件域与禁触清单

实现代理只许修改 `src/boardwise/engines/drawcompiler.py`，新建 `tests/test_717f_boot0_flag_joint_corridor.py`，写 `evidence/717f_draw/implementation.md` 和本批日志/探针。主代理负责其余证据、任务书和文档。禁止改其它生产/core/CLI/既有测试/fixtures/717A–E 原证据；禁止真机、bridge、daemon、git 写、删除和全量。

## ④ 交付物与验收

- 先用实际标签、载体、旗标引线/box 坐标说明谁挡谁，复用既有预约/选位，不新增第二套布局器或路由器。
- 同一 MCU + BOOT0_N localLabelObligations 必须得到 1 候选，恰好 2 标签、2 条各连接一个引脚的短载体；C5.1 VCC 引线 gap≥2 且 S-22 保持。
- saved finding/hard/grammar 为空，R2.1/U1.12 同组，28 已接脚、52 未提及脚，其余网保持。
- 新测试含通用因果反例和 MCU 集成断言；至少两类生产变异先红，cp+SHA 恢复。
- 主代理独立审 diff、复跑变异、重编渲染并派新盲读者；0 候选或需扩页/放宽阈值即停止交接。

## ⑤ 纪律与红线

不得再试 stub 模式凑绿，不得删除旗标/标签、隐藏网络、扩页、调松 717C 间距或硬编码 R2/C5/BOOT0_N/坐标。机器绿不代替视觉。

## ⑥ 预算与交卷格式

实现代理最多 40 步或 30 分钟；主代理与一名新盲读者合计最多 45 步或 35 分钟。交卷带冲突坐标、diff 摘要、命令→汇总行、变异原文、SHA 恢复、候选/逐脚/视觉与未做项。

## 结果（2026-12-16）

**显式成对标签路径修复，BOOT0/R2/C5/S-22 独立视觉均 pass；自动策略未做。** 联合旗标错位、标签属性框预约和同轴优先共同得到 1 候选。R2.1 竖直 5、U1.12 水平向左 5，旧 U 线消失；C5 最小 gap 4.5。28 wired、52 unmentioned、saved/hard 为空。主代理三类变异均先红恢复，最终 focused 21+39 项通过。公共地长回路、源网 BOOT0 语义和原生另留。见 `evidence/717f_draw/REPORT.md`。
