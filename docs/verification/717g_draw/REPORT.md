# 717G — 过弯信号自动成对标签：完成结构策略后止于外来引脚墙

## 当前结论

**停止/未验收。当前生产树为 2 failed, 6 passed，不能宣称自动标签或 717F 显式标签在当前 SHA 可用。** 自动过弯检测、来源审计和短网对照已经实现并一度通过广泛回归，但主代理高倍复核发现 C5 VCC 横段穿过 R2.2 自有引脚线。接入正确 guard 后，现有横向搜索没有合法替代。

当前生产 SHA-256：`9148DD9B603429C2EF0D545AB9E04A0999AB418192354124D7F1C92579AC4BFD`。

## 已实现的自动结构策略

- `_route_bend_count` 统计真实方向变化，`S09_MAX_ROUTE_BENDS=2`；仅两成员、单连续导线、signal、实际 >2 弯且无显式标签/直连义务的网触发。
- `compile` 包装 `_compile_once`：先原样编译，再在内存 PresentationSpec 副本中派生现有 LocalLabelObligation，复用同一编译与 717F 联合选位。失败保留原连续导线候选并记录尝试。
- 原 PresentationSpec 对象/JSON 未改，plan 保留原 digest；派生写入 `auto-local-label:` notes 与 `label_fallbacks`，stage=`route-bends`。
- 主代理原声明重编曾得到 BOOT0_N 2 标签、2 条同轴 5 单位短载体，NRST_N 保持一条连续直线；原文件 SHA 与 plan source digest 一致。广泛邻域 `focused-b243534cd5` 为 **191 passed, 2 skipped**，跨题型 `focused-e6490dbf67` 为 **39 passed**。
- 主代理两类结构变异均先红：阈值 99 为 `2 failed`，取消弯数筛选为 `1 failed, 1 passed`；当时 SHA 恢复一致。

这些是策略有效性的实测，但不是当前可交付状态。

## 主代理发现的引脚线缺陷

独立盲读对 BOOT0 长网和短网保持给 pass，但对 R2/C5 通道列未决。补高倍局部后确认：

- 当时 C5.1 VCC 路径为 `(125,585)→(125,590)→(95,590)→(95,595)`。
- 横段 `(125,590)→(95,590)` 穿过 R2.2 的 pin wall `(119.5,586)-(120.5,595)`，即 x=120、y=585→594.5 的自有引脚线。
- 这不是 body 穿越，readability hard 仍为空，但图面确实像接 R2.2，不能把未决解释成分辨率不足。

原文在 `blind_reply.txt`，高倍图为 `r2-c5-detail.png`；该候选不验收。

## 当前停止态

实现代理新增 `_foreign_pin_lead_walls` 与 `_lead_hits_pin_wall`，复用 `_pin_walls` 和 placed poses/origins，只豁免当前 member 自己的引脚线；`_lateral_flag_lead` 三段都检查。通用 pin-wall 反例与变异证明 guard 有效。

但现有搜索右移候选被既有 span/fits 拒绝、左移候选被 pinwall 拒绝：

- 显式 BOOT0_N localLabelObligations：**0 候选**。
- 原 MCU 自动路径：派生失败后保留原三弯 U 线，`label_fallbacks=[]`，没有自动标签。
- 主代理独立 focused `focused-c7635287aa`：**2 failed, 6 passed in 62.77s**。失败为 717G 原 MCU 自动标签和 717F 显式标签；717C 三项与通用反例通过。
- `current-state.json` 固化原 U 线、显式 0 候选及旧路径命中 pin wall 的坐标。

## 下一步最小动作

新增一种**通用合法首段方向/横向行**能力，使 C5.1 能同时满足既有 span、旗框、本体间距和外来 pin wall；不得删除 guard、放宽检查或回滚到已知穿引脚线路径。完成前不恢复视觉 pass 声明。717F 的通过结论只属于其历史 SHA 与当时证据，当前生产红项优先。

未跑全量、真机、bridge、daemon、提交或发布。实现代理一名、独立视觉代理一名，主代理完成原声明重编、广泛回归、两类结构变异、高倍缺陷复核和当前红项复验。声明钉 `focused-b5fff70a1b` 为 **109 passed in 4.63s**。
