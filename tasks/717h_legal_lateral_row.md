# 717H　同时满足旗框、pin wall 与 S-22 的通用横向路径

## ① 前因后果

717G 自动过弯标签曾出候选，但主代理发现 C5.1 VCC 横段穿 R2.2 pin wall。接入 `_foreign_pin_lead_walls`/`_lead_hits_pin_wall` 后，显式标签 0 候选、自动回 U 线，当前 2 failed/6 passed。C5.1 的右移候选被既有 span/fits 拒绝，左移候选统一命中 pin wall；需要通用合法首段方向、横向行或偏移范围扩展。

## ② 当前树状态

HEAD `60e2276da096f942b0f9ff71919ce5f0c52eb73c`，混合未提交树。当前生产 SHA `9148DD9B603429C2EF0D545AB9E04A0999AB418192354124D7F1C92579AC4BFD`。旧缺陷路径 `(125,585)→(125,590)→(95,590)→(95,595)` 命中 R2.2 wall `(119.5,586)-(120.5,595)`；禁止恢复它。自动结构策略、717F 联合选位和 717C 间距均保留。

## ③ 文件域与禁触清单

实现代理只许修改 `src/boardwise/engines/drawcompiler.py`，新建 `tests/test_717h_legal_lateral_row.py`，写 `evidence/717h_draw/implementation.md` 和本批日志/探针。不得改 core/CLI/其它生产/既有测试/fixtures/717A–G 原证据；禁止真机、bridge、daemon、git 写、删除和全量。

## ④ 交付物与验收

- 原 MCU 自动路径与显式 BOOT0_N 标签路径都得到 1 候选，2 个同轴短标签、NRST_N 连续、C5.1 VCC 引线合法。
- C5.1 路径不得命中任何外来 pin wall，距 R2 本体 ≥2，S-22 首段沿轴；saved/hard/grammar 为空，28 wired、52 unmentioned、其余网保持。
- 扩展必须属于既有 S-22/旗标路径族，所有 guard 原样执行；不得硬编码网名/器件/坐标，不得删除 pin-wall/body/span/fits 检查或只放宽阈值。
- 新测试含通用路径反例、自动与显式 MCU 集成断言；至少两类生产变异先红，cp+SHA 恢复。
- 主代理独立审 diff、变异、原声明重编、高倍渲染和新盲读。

## ⑤ 纪律与红线

不得通过扩页、删旗/标签、隐藏网络、降低检查或恢复旧缺陷路径凑绿。若需要第二套路由器或仍 0 候选，停止交接。

## ⑥ 预算与交卷格式

实现代理最多 40 步或 30 分钟；主代理与一名新盲读者合计最多 45 步或 35 分钟。交卷带候选拒绝分布、路径坐标、diff、命令→汇总、变异、SHA、逐脚/视觉与未做项。

## 结果（2026-12-17）：停止/未交付

首轮 70 外轴被主审拒绝并撤回，生产恢复 `9148DD9B…AC4BFD`。≤60 的单行、fits 与五腿搜索均无合法候选；当前自动回 U 线、显式 0 候选。主代理上限/pin-wall 测试 3 passed；合并聚焦 2 failed, 23 passed，红项仍为 717G/717F。下一步做标签预留与 C4/C5 旗框/GND 走线联合选位或局部座位重排，不扩大引线预算。见 `evidence/717h_draw/REPORT.md`。
