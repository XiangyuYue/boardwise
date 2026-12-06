# 700X3：v2 可测量的文字盒进入路由障碍

> 状态：**停止 / 未验收**。文字盒障碍使 700W hard 清零、verify 通过，但 softFloor 仍有
> S-09 单线 4 弯；主代理亲看反馈图，大 U 绕行与 13 bends/1665 使视觉判废。
> 证据：`evidence/700x3/MAIN-REVIEW.md`。不交付、不 apply、不写 EDA。

## ① 前因后果

700W 的 U4 旋转后，700X 消除了 U4 body/lead，700X2 消除了 R7 body/lead，但新路径在
`(1140,332.5)` 穿过 SEC_GND 旗标 f10 的文字盒，产生 `wire-through-body` 与 `text-on-wire`。
主因不是路径需要放宽，而是 `plan_wires` 的障碍没有文字范围。700X2 已停止，未 apply。

本批只允许复用现有 readability 已计算的文本盒（含 flag/label/part text）作为 v2 可选障碍，
不新造字体测量、不删文字、不改阈值。目标是同一 700W 案例 proof 全绿；若仍出现新 hard 或无合法路，
保留拒绝停止。

## ② 当前树状态

- HEAD `80d31f2`，混合未提交；其它线/701A/install-skill hunk 保留。
- `moveblock.py=101E31F4B658E1B7B492E389559CE5F40D4381290DA59D6246738C9B7C16295A`，
  已含 v2 vacated/occupied/sibling/旋转件和非移动件 body+lead。
- 当前 700W：R7 body/R7.2 lead 消失，identityDifferences=[]，只剩 f10 文字盒相关 2 条 hard。
- `changeplan/agentadjusted/cli/addcomponent/readability` 只读；700W 输入与证据禁改。
- 备份 `.tmp_700x3/baseline/`；v1 行为与既有 700V 系列验收不得改变。

## ③ 文件域与禁触清单

只允许修改 `src/boardwise/engines/moveblock.py` 的 v2 `_redraw_field/plan_wires` 必要段；
新建 `tests/test_700x3_text_obstacles.py`；写 `.tmp_700x3/**`、`evidence/700x3/**`、`.tmp_pt_700x3*`。
可在 `.tmp_700x3/` 复制并最小调整 700W chain 以喂入现有 readability 文本盒，旧 `.tmp_700w` 不改。
禁止其它生产/旧 tests/docs/P5/700A–X2 证据；禁止 git、删除/移动、自动清理、daemon/bridge/EDA/native、
全量、额外代理/workflow、路由梯或新字体估算。

## ④ 交付物与验收

1. 新测试先红：v2 接收调用方提供的已测量 text boxes 并加入 `ObstacleField.boxes`，使 router
   绕过旗标/标签文字；v1 字段和调用序不变。没有提供文本盒时必须标为未覆盖，不得伪造已避开。
2. 在 700X3 的 700W chain 副本中，用现有 `readability._text_boxes`（或现有公开等价入口）从
   beforeLayout+profiles 生成文本盒并传给 plan_wires；不得手写 f10 坐标或另一套文本测量。
3. 重跑同一 700W：proof `review.ok=true`、verify 全量通过；32+2NC 四空、softFloor=[]，
   无 hard/180°/未声明T/文本离线/文字穿线。若改道后仍有新 hard，停止，不扩页框或删文字。
4. 聚焦：新测试 + 700W 重放 + 700X/X2 + 700V3A/V3/V2/V + 037 + 700R/S1/S2/T + 053B，
   独立 basetemp、`-n 6 --dist loadfile`，不跑全量。
5. 两项变异：①文本盒不加入 boxes；②P5 chain 不向 planner 提供文本盒，均须对应红项并 cp+SHA 恢复。
   主代理独立复验并亲看 after feedback 渲染。
6. 证据 `evidence/700x3/`：first-red、字段、700W hard 对照、proof/聚焦/变异日志、最终 SHA、
   未覆盖项。proof ok 仍需主代理视觉，不称 P5/native/发布完成。

## ⑤ 纪律与红线

不得改 addcomponent/wire_route、readability、网表、页框、阈值、附件、文字或旧断言；
不得 skip/xfail、删标签、隐藏文字、把缺文本盒说成没有文字，或把 after 红项当作规划期避让。
相同拒因两轮无新证据、需要第二生产文件/新字体估算/路由梯才能继续时停止。临时文件全部保留。

## ⑥ 预算与交卷格式

一个实施子代理，显式 `opencode-go/deepseek-v4.1-flash`，最多 20 步或 15 分钟。
交回 ≤1600 字：diff、first-red、命令→汇总行、proof、两变异恢复 SHA、未覆盖项。
超预算或有本批红项只能停止/未验收。主代理亲看 diff、独立变异和复跑。
