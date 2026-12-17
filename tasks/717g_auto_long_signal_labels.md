# 717G　过弯信号自动转入成对标签路径

## ① 前因后果

717F 已证明 BOOT0_N 的显式 localLabelObligations 可通过联合选位得到 2 个同轴短标签，三项视觉 pass；但原 presentation 不加声明时仍画四弯 U 线。目标是把已验证能力接入自动策略，同时保留原输入来源和短网连续导线。

## ② 当前树状态

HEAD `60e2276da096f942b0f9ff71919ce5f0c52eb73c`，混合未提交树。717F 生产 SHA `EDBAF3C6F343C7FD0125152D44E45E8FC65AF317B47BBEE09504F4431185EE26`，v2 geometry `c91196c58561d7975e1ae3327a777bdd176c90e5cbddb7fedeca41de6fa16007`。717F 显式声明路径可用，自动策略尚未实现。

## ③ 文件域与禁触清单

实现代理只许修改 `src/boardwise/engines/drawcompiler.py`，新建 `tests/test_717g_auto_long_signal_labels.py`，写 `evidence/717g_draw/implementation.md` 和本批日志/探针。主代理负责其余证据、任务书和文档。禁止改 core/CLI/其它生产/既有测试/fixtures/717A–F 原证据；禁止真机、bridge、daemon、git 写、删除和全量。

## ④ 交付物与验收

- 原 MCU presentation **不加 localLabelObligations** 自动得到 BOOT0_N 的 2 标签/2 同轴短载体，旧 U 线消失；NRST_N 等短网仍连续拉线。
- 触发必须来自实际路线结构（如 S-09 过弯），不得硬编码网名/器件/坐标，不得把 ≥200 当新的固定门槛，不得所有网一律标签化。
- 复用现有变体/重选/回退与 717F 联合选位，不新增第二套布局器或路由器。
- 原 presentation digest 必须可审计，自动派生标签决策写入 notes/label_fallbacks 或等价证据；不得偷偷改写原声明或丢失重现信息。
- saved/hard/grammar 为空，28 wired、52 unmentioned、其余网保持；新测试含短网对照和通用因果反例，至少两类生产变异先红，cp+SHA 恢复。
- 主代理独立审 diff、复跑变异、原声明重编渲染并派新盲读者。

## ⑤ 纪律与红线

不得修改原 JSON、伪造 localLabelObligations 输入、扩页、隐藏网络、放宽 717C 间距或把显式声明结果冒充自动结果。需要改 core 才能保持来源时停止交接，不绕 shared 集成锁。

## ⑥ 预算与交卷格式

实现代理最多 40 步或 30 分钟；主代理与一名新盲读者合计最多 45 步或 35 分钟。交卷带触发结构、来源记录、diff 摘要、命令→汇总行、变异、SHA、候选/逐脚/视觉与未做项。

## 结果（2026-12-16）：停止/未验收

自动过弯策略与来源审计已实现，广泛邻域曾 191 passed、跨题型 39 passed，两类结构变异先红。主代理随后发现 C5 VCC 横段穿 R2.2 pin wall；新增 guard 后显式标签 0 候选，自动路径退回 U 线。当前 SHA `9148DD9B…AC4BFD`，主代理实测 **2 failed, 6 passed**。下一步新增通用合法首段方向/横向行，禁止删除 guard 或恢复旧缺陷路径。见 `evidence/717g_draw/REPORT.md`。
