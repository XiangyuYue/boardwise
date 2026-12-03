# 700V3：move-block v2 工作单与 fake live plan/apply

> 状态：在途（701A 收口后续跑）。23 项因果测试已先红（21 failed / 2 passed）。
> 701A 的 hunt 证据已核，后续 install-skill 增量也与 move 无重叠；以最新 CLI SHA
> `40E059EAEC2C9C72CD9126B31726200988304DAC32F86AB0CF2F7C2F059C2570` 刷新基线，
> 全部既有 hunk 保留，只做 fake live plan/apply。不做真机、P5、镜像或文档收尾。

## ① 前因后果

用户授权修器件旋转能力。700V 已落 ChangePlan v2，700V2 已把 pin/wire/bbox/text 的离线投影
接通；主代理补修 vacated-pin 障碍后，聚焦 **342 passed in 7.04s**，两项独立变异先红并恢复。
但 `agentadjusted` 工作单没有 `toRotation`，CLI 仍只按平移规划/写回，postcondition 仍要求
from.rotation 不变，无附件 v2 还可能绕过 after-proof，故完整能力尚不可用。

本批只接消费者②：fake live plan/apply。完成条件是：单个未镜像普通器件的工作单旋转能经
现有 `_cmd_edit_plan_move` 生成 v2 plan/proof，并由 fake apply 用 `editor_pose()` 写回和回读；
错误角度、缺 proof、镜像、多器件和网表变化零保存。文档与真实 P5 留后续小批。

## ② 当前树状态

- HEAD `80d31f2`，混合未提交；其它线/700A–U 改动禁触。
- `changeplan.py` = `1BCA969371344E0B1572EF559BCF5CBA1B6734D775CA969901C117AB35515362`（只读）。
- `moveblock.py` = `6FE38975B7B62358921541B7FFE01FB158F1D31545E971C4ADB4F8F308240644`，
  本批只准改 v2 postcondition 必要段。
- `agentadjusted.py` = `8FF4467F7365B64F303E3D67CFE334CABCBDD535DCBA06DD0398CD703EB36200`；
  `cli.py` = `40E059EAEC2C9C72CD9126B31726200988304DAC32F86AB0CF2F7C2F059C2570`
  （含已收口的 701A hunt 与后续 install-skill hunk，全部保留）。
- 离线事实：v2 from/to 为 LayoutPlan/file 角；live geometry raw 为宿主角，写回只能复用
  `engines.draw.editor_pose()`（其逆转换同形），禁止另写符号矩阵或第二套角度表。

## ③ 文件域与禁触清单

只允许：

- `src/boardwise/engines/agentadjusted.py`：可选 `toRotation` 与工作单校验；
- `src/boardwise/cli.py`：move plan/apply 的 v2 必要段；
- `src/boardwise/engines/moveblock.py`：v2 postcondition 必要段；
- 新建 `tests/test_700v3_repose_live.py`；
- `.tmp_700v3/**`、`evidence/700v3/**`、`.tmp_pt_700v3*`。

禁止改 changeplan/docs/其它 tests/connector/dsh/Rust/build/lib/fixtures/P5/700A–V2 证据。
不得改布局算法、readability、drawcompiler、recompile-with-locks、CLI 命令行参数或 DSH 工具。
禁止 git、删除/移动、自动清理临时目录、daemon/bridge/EDA/native、全量、额外代理/workflow。

## 公开边界与 negative control

- 工作单 `toRotation` 为 file 角，只在单器件、未镜像、afterInput 必填时允许；实际旋转时
  `(dx,dy)=(0,0)` 合法。无 toRotation 的旧工作单字节、零位移拒绝和 CLI 调用序完全不变。
- v2 的 `attachmentDecisions` 可为空（仅无受影响附件），旧空表拒绝不变；keep 可用，
  move-with-group、镜像、多器件、非90倍数、同角伪 v2 具名拒绝。
- live plan 将 geometry raw rotation 转成 file 角再调用 700V2 planner；PlanMove from/to 均 file 角。
  apply 写参只在 v2 增加 `rotation=editor_pose(to_rotation)`，v1 不写该键。
- `postcondition_problems`、stale/already-applied、失败回读在 v2 必须比较转换后的目标角；
  错误宿主角不得判成功或 already_applied。v1 raw 判定保持原样。
- 无附件 v2 与有 keep 的 v2 都必须有有效 after-proof 才能 apply；缺/坏 proof 零写。
- fake 只证明调用与回读合同，不声称真实 V3/V4、保存、容器、多板、CBB/netflag 已覆盖。

## ④ 交付物与验收

1. 新测试先在当前生产上针对因果项先红：toRotation 不存在、CLI 不写旋转、无附件 v2 proof 缺口。
   保存 first-red，不能只靠旧恒绿断言。
2. 工作单：旧冻结文档逐字节不变；v2 单件零位移成功；镜像/多器件/非90/同角/缺 afterInput/
   旧空 decisions 等逐项拒绝；空 decisions 仅在 v2 可配 afterInput。
3. fake live plan：raw→file 后生成正确 v2 from/to、wireOps 和 proof；90° 与 270° 不转反；
   无 toRotation 的旧 bridge 调用序和 plan JSON 不变。
4. fake apply：写参 rotation 必须经 `editor_pose`；position+角度+pin/netlist 回读全部满足才成功。
   错误角度、错误 pin、网表变化、缺 proof、move-with-group、镜像均不保存/不写（按阶段）。
5. 两个消费者合验：700V2 离线 after-proof 继续通过；fake live plan/apply 通过；旧 review/edit
   和 v1 计划不新增字段、动作或 verdict 变化。
6. 聚焦：新测试 + 700V/V2 + 037 + 700R/S1/S2 + 700T after-proof/apply + agentadjusted + 591 +
   053B + 540 CLI + owner/rules，独立 basetemp、`-n 6 --dist loadfile`，不跑全量。
7. 至少两项生产变异：①apply 不写/错写 rotation 或 postcondition 不查目标角；②无附件 v2 的
   proof 守卫被移除，均须先红并 `cp` 恢复 SHA。主代理会独立复验。
8. 证据 `evidence/700v3/`：first-red、fake 调用/回读、聚焦/变异日志、最终 SHA、未覆盖项。
   文档未做必须明示，不得称 shared 集成或 P5 已完成。

## ⑤ 纪律与红线

不得新增 CLI 参数、DSH 工具或 connector 写面；不得把宿主角直接当 file 角、绕过 editor_pose、
让无附件 v2 无 proof apply、删改宽旧断言、skip/xfail、改网表/页框/文字/阈值凑过。
相同拒因两轮无新证据、需要改第四文件/镜像/多器件/真机才能继续时立即停止交接。
所有临时文件保留，禁止 rm/unlink/TemporaryDirectory 自动清理。

## ⑥ 预算与交卷格式

一个新实施子代理，显式 `opencode-go/deepseek-v4.1-flash`，最多 40 步或 30 分钟。
交回 ≤2000 字：实际 diff、first-red、fake 写参/回读、命令→汇总行、两项变异恢复 SHA、
未覆盖项。超预算或有本批红项只能交停止/未验收。主代理亲看 diff、独立变异和复跑。
