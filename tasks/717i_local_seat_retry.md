# 717I　旗标空间不足时的局部座位重排

## ① 前因后果

717H 已证明 ≤60 内没有合法 C5.1 旗标路径：BOOT0_N 标签预留、C4 旗框与 GND 走线联合封死；70 外轴已撤回。当前自动回 U 线、显式标签 0 候选。下一最小动作是在不改功能归属的情况下重排局部座位，优先评估把 C5 储能/去耦件沿当前行外移，给自身近端旗留空间。

## ② 当前树状态

HEAD `60e2276da096f942b0f9ff71919ce5f0c52eb73c`，混合未提交树。生产 SHA `9148DD9B603429C2EF0D545AB9E04A0999AB418192354124D7F1C92579AC4BFD`。C5 原 origin `(125,565)`，R2 `(120,605)`，C4 `(175,570)`；R2.2 pin wall `(119.5,586)-(120.5,595)`。717H 的 ≤60 无解证据在 `evidence/717h_draw/implementation.md`。

## ③ 文件域与禁触清单

实现代理只许修改 `src/boardwise/engines/drawcompiler.py`，新建 `tests/test_717i_local_seat_retry.py`，写 `evidence/717i_draw/implementation.md` 和本批日志/探针。不得改 core/CLI/其它生产/既有测试/fixtures/717A–H 原证据；禁止真机、bridge、daemon、git 写、删除和全量。

## ④ 交付物与验收

- 先用实际候选证明最小座位方向，复用既有 placement retry/variant，不新增第二套布局器；功能 module/island、电路网表与成对去耦顺序不变。
- 原 MCU 自动路径与显式 BOOT0_N 标签路径均得到 1 候选：2 个同轴短标签、NRST_N 连续、C5.1 VCC 近端旗合法。
- C5.1 距旗 anchor ≤60，路径不命中任何外来 pin wall，距 R2 本体 ≥2，S-22 首段沿轴；saved/hard/grammar 空，28 wired、52 unmentioned、其余网保持。
- 新测试含通用座位重排反例、自动与显式 MCU 集成断言；至少两类生产变异先红，cp+SHA 恢复。
- 主代理独立审 diff、变异、双入口重编、高倍渲染和新盲读。

## ⑤ 纪律与红线

不得硬编码 R2/C5/BOOT0_N/坐标，不得扩页、改 `FLAG_LEAD_LIMIT`、删 guard、隐藏网络、恢复旧穿线路径或用手写最终 LayoutPlan 冒充自动重排。若只能得到手工坐标可行而生产无法选择，停止交接。

## ⑥ 预算与交卷格式

实现代理最多 40 步或 30 分钟；主代理与一名新盲读者合计最多 45 步或 35 分钟。交卷带座位对照、diff、命令→汇总、变异、SHA、逐脚/视觉与未做项。

## 结果（2026-12-17）

**局部座位重排通过，717G/F 红项转绿。** 生产自动将 C5 从 `(125,565)` 左移到 `(115,565)`，C5.1 旗距 10，pin-wall 0 命中，R2 gap 4.5277；自动与显式均 1 候选，独立视觉四项 pass。主代理合并 focused 36 项通过，两类变异先红，恢复后 11 项通过；墙钟闸已补齐。后续转向未见拓扑与声明扰动，不以参考图模板冒充泛化。见 `evidence/717i_draw/REPORT.md`。
