# 700X2：v2 非移动件 body 与 pin lead 进入路由场

> 状态：**部分修复 / 未验收**。非移动件 body/lead 已加入障碍，R7 两项 hard 消失，但新路径
> 穿过 SEC_GND 旗标文字盒；700X3 补文本盒后 hard 清零，仍有 S-09 与视觉判废。
> 详见 `evidence/700x3/MAIN-REVIEW.md`。不做姿态平移、真机或发布。

## ① 前因后果

700W 的 U4 旋转保持电气身份但有穿 U4、压 U4.1、LED_K 竖排三条 hard。700X 已把旋转件 body/lead
纳入路由场，主代理复跑确认前两条转到不动的 R7：`wire-through-body + R7`、
`wire-on-pin-line + R7.2`，LED_K 因改道自然水平且未删。根因是 `avoid_from_geometry` 仍不含
非移动件实测 bbox/lead；只修旋转件不够。700X 因任务书目标“只剩 name-row-vertical”未达成，
不能交通过。

本批只补非移动件障碍。完成条件是同一 700W chain 达到 proof ok、32+2NC 四空、softFloor=[]、
无 hard/180°/未声明T，而不是把 R7 的问题搬到别处。

## ② 当前树状态

- HEAD `80d31f2`，混合未提交；其它线与 701A/install-skill hunk 保留。
- `moveblock.py=DFC9AB9604A5AE4A62F0A684236F53A57B7737B65A38B700F4AAED52E958FD91`，
  已有 v2 vacated/occupied/sibling/旋转件 body+lead。
- 主代理实测当前：新测试 5 passed；700W chain exit1，hard 仅 R7 body/R7.2 lead，LED_K 竖排已消失。
- `changeplan/agentadjusted/cli/addcomponent/readability` 只读；700W 输入与证据禁改。
- 备份 `.tmp_700x2/baseline/`；v1 行为与 700V2/V3/V3A 验收结果不得改变。

## ③ 文件域与禁触清单

只允许修改 `src/boardwise/engines/moveblock.py` 的 v2 `_redraw_field/plan_wires` 必要段；
新建 `tests/test_700x2_page_obstacles.py`；写 `.tmp_700x2/**`、`evidence/700x2/**`、
`.tmp_pt_700x2*`。禁止其它生产/旧 tests/docs/P5/700A–X 证据；禁止 git、删除/移动、自动清理、
daemon/bridge/EDA/native、全量、额外代理/workflow、路由梯。

## ④ 交付物与验收

1. 新测试先红：v2 的非移动件 bbox 进入 boxes，page_pins 覆盖的非移动 pin lead 进入 edges；
   移动件自己的 vacated 旧 pin 不能复活，非移动件原点/body 仍须保留。v1 字段与调用序不变。
2. 复用 `geometry.bboxes`、现有 `page_pins` 与 700X 的 lead/body 计算，不写死 R7/U4 或新矩阵。
   page_pins 未覆盖时不得声称非移动 lead 已证明；body bbox 缺失按既有未覆盖边界披露。
3. 重跑同一 700W chain：proof 必须 `review.ok=true`、verify 全量重算通过；32+2NC、
   missing/extra/unwired/wiredNc 全空、softFloor=[]，无 hard/180°/未声明T/文本离线。
   不得只把 R7 的问题搬到 R8/R9/U4 或重新制造竖排名字。
4. 聚焦：新测试 + 700W 重放 + 700X + 700V3A/V3/V2/V + 037 + 700R/S1/S2/T + 053B，
   独立 basetemp、`-n 6 --dist loadfile`，不跑全量。
5. 两项变异：①非移动 body boxes 不加入；②非移动 lead runs 不加入，均先红后 cp+SHA 恢复。
   主代理独立复验并亲看 after feedback 渲染。
6. 证据 `evidence/700x2/`：first-red、字段、700W hard 对照、proof/聚焦/变异日志、最终 SHA、
   未覆盖项。proof ok 仍需主代理视觉，不称 P5/native/发布完成。

## ⑤ 纪律与红线

不得改 addcomponent/wire_route、网表、页框、阈值、附件、文字或旧断言；不得 skip/xfail。
不得通过不读 page_pins/不读 bbox 伪造“已避开”，不得让合法共享 pin/附件 endpoint 变成拒绝。
相同拒因两轮无新证据、需要第二生产文件/路由梯/删标签才能继续时停止。临时文件全部保留。

## ⑥ 预算与交卷格式

一个实施子代理，显式 `opencode-go/deepseek-v4.1-flash`，最多 20 步或 15 分钟。
交回 ≤1600 字：diff、first-red、命令→汇总行、proof、两变异恢复 SHA、未覆盖项。
超预算或有本批红项只能停止/未验收。主代理亲看 diff、独立变异和复跑。
