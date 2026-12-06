# 700X：v2 旋转后的 body 与 pin lead 进入路由障碍

> 状态：**部分修复 / 未验收**。旋转件 body/lead 已加入障碍，U4 两项 hard 消失，但问题转移
> 到非移动件 R7，未达到任务书“只剩 name-row-vertical”。后续由 700X2/700X3 继续，
> 最终仍因 S-09 与视觉判废。详见 `evidence/700x3/MAIN-REVIEW.md`。

## ① 前因后果

700W 的 U4 90°→0° 保持 32 应接脚+2NC 与全部身份，但 after 有 3 条 hard：FB_SENSE 穿 U4
本体、另一段沿 REF 引脚线、LED_K 竖排。主代理重建 plan/proof SHA 一致并亲看放大图，确认前两条
不是误判：`_redraw_field` 的 `avoid_from_geometry` 默认 boxes 为空，v2 只补了 pin 点，没把旋转后的
body box 和 pin lead 告诉 router。第三条是独立的名字载体问题，本批不得删标签或放宽 `name-row-vertical`。

本批只补 body/lead 障碍，目标是同一 700W 离线案例由 3 条 hard 降为只剩 `name-row-vertical`，
而不是把三条都掩盖。之后再由独立小批评估平移。

## ② 当前树状态

- HEAD `80d31f2`，混合未提交；其它线/701A/install-skill 全部保留。
- `moveblock.py=DA9D5AE163464996393A87F9AB20937373BB12219DD019B619E592B16CF03B59`，
  包含已验收的 vacated/occupied/sibling 逻辑，本批只准加必要 v2 障碍。
- `changeplan.py=1BCA9693…5362`、`agentadjusted.py=94D85497…8BB2`、`cli.py=D1D7A0C2…5246` 只读。
- 700W 证据与输入只读；before/after 32+2NC、四空、softFloor=[]，hard 恰为上三类。
- 备份 `.tmp_700x/baseline/`；v1 路径、700V2/V3/V3A 已验收行为不得改变。

## ③ 文件域与禁触清单

只允许修改 `src/boardwise/engines/moveblock.py` 的 v2 `_redraw_field/plan_wires` 必要段；
新建 `tests/test_700x_body_lead_obstacles.py`；写 `.tmp_700x/**`、`evidence/700x/**`、`.tmp_pt_700x*`。
禁止改 addcomponent/cli/changeplan/agentadjusted/readability/其它 tests/docs/P5/700A–W 证据。
禁止 git、删除/移动、自动清理、daemon/bridge/EDA/native、全量、额外代理/workflow、路由梯。

## ④ 交付物与验收

1. 新测试先红：v2 旋转后目标 body box 进入 `ObstacleField.boxes`；从旋转后 pin 到本体/目标原点的
   lead run 进入 `edges`，使 router 不能沿 lead 或穿 body。v1 不传新参数，字段与调用序不变。
2. 复用现有 `_geometry_box/_repose_box/transform_point`，不得新造旋转矩阵。lead 必须由实测当前 pin、
   旋转后 tip 与 body/原点关系计算，不能写死 U4 坐标。body bbox 缺失时按现有 check_target_free
   的未覆盖边界披露，不能伪称已避开。
3. 跑同一 700W chain（只读输入，输出到 700X 证据）：三条 hard 中 `wire-through-body` 与
   `wire-on-pin-line` 必须消失，`name-row-vertical` 必须仍在；32+2NC、四空、softFloor=[] 不变。
   若仍穿 body/lead 或名字也被人为放宽，停止。
4. 聚焦：新测试 + 700W 重放 + 700V3A/V3/V2/V + 037 + 700R/S1/S2/T + 053B，独立 basetemp、
   `-n 6 --dist loadfile`，不跑全量。
5. 两项变异：①不加入 occupied body boxes；②不加入 lead runs，均须对应测试先红并 cp+SHA 恢复。
   主代理会独立复验和亲看新渲染。
6. 证据 `evidence/700x/`：first-red、障碍字段、700W hard 前后对照、聚焦/变异日志、最终 SHA 和
   未覆盖项。本批只证明 body/lead 路由场，不称 P5 或整个绘图完成。

## ⑤ 纪律与红线

不得改 addcomponent/wire_route、网表、页框、阈值、名字/位号/值、附件或旧断言；不得 skip/xfail。
不得把 lead 当可任意穿行的普通线、把 body 当可穿越的原点，或靠 after 红项代替规划期障碍。
相同拒因两轮无新证据、需要第二生产文件/路由梯/删标签才能继续时停止。临时文件全部保留。

## ⑥ 预算与交卷格式

一个实施子代理，显式 `opencode-go/deepseek-v4.1-flash`，最多 25 步或 20 分钟。
交回 ≤1600 字：diff、first-red、命令→汇总行、700W hard 对照、两变异恢复 SHA、未覆盖项。
超预算或有本批红项只能停止/未验收。主代理亲看 diff、独立变异和复跑。
