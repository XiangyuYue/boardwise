# 700Z：agent 显式 wirePaths 的受守卫合同

> 状态：在途。只做显式正交路径的规划与 after-proof，不做 P5、真机或路径搜索。

## ① 前因后果

700W–700Y 证明：v2 旋转可保持电气身份，但通用 router 在复杂反馈区产生大 U 与 S-09，
连续调平移也失败。当前 `wireRoutes: straight` 只允许轴对齐直连，无法表达 agent 已判断的
少量正交折线。用户要求继续，下一步应让 agent 决定局部路径、现有检查器验收，而不是继续扩路由梯。

本批新增可选 `wirePaths`：工作单按 wirePrimitiveId 给出完整点列，现有 `plan_wires` 不搜索，
只负责端点/形状/附件/兄弟线校验与 after-proof。先在合成 v2 夹具闭环，真实 P5 应用另批。

## ② 当前树状态

- HEAD `80d31f2`，混合未提交；其它线/701A/install-skill hunk 保留。
- `moveblock.py=104EA0A3FC71531CE851A9DA17CD700C0D1DC1DC32DA61EDCE8050772586C209`、
  `agentadjusted.py=94D854972868773A04A72E7FCBE71945F25FA121E06DB1DE8669C9F0CBFF8BB2`、
  `cli.py=D1D7A0C2883F487DDF61026E98D1B431050C019467781D9F3D126D392E485246`、
  `changeplan.py=1BCA9693…5362`（只读）。
- v1 旧工作单/计划/调用序与 700V 系列 fake 结果必须不变；v2 单未镜像旋转边界不变。
- 备份 `.tmp_700z/baseline/`；700W/X3 证据只作后续输入，本批不修改。

## ③ 文件域与禁触清单

只允许：`src/boardwise/engines/agentadjusted.py` 的可选 `wirePaths` 工作单校验；
`src/boardwise/engines/moveblock.py` 的 `plan_wires` 显式路径分支；
`src/boardwise/cli.py` 的 move plan 传递必要段；新建 `tests/test_700z_agent_wire_paths.py`；
`.tmp_700z/**`、`evidence/700z/**`、`.tmp_pt_700z*`。
禁止 changeplan/addcomponent/readability/其它生产/旧 tests/docs/P5/700A–Y 证据；禁止 git、删除/
自动清理、daemon/bridge/EDA/native、全量、额外代理/workflow、第二 router/评分器。

## 公开合同与 negative control

- `wirePaths` 仅与 attachmentDecisions+afterInput 和 v2 `toRotation` 同用；旧无该键文档逐字节不变。
  每个 id 必须是本次触及的 boundary wire，点列至少 2 点、有限数值、相邻水平或垂直、无重复点。
- 路径必须始于旋转后的 group pin，止于原 far endpoint 或 keep 附件锚点；不得用于 internal wire、
  move-with-group stub、未知线或与 wireRoutes 同线冲突。方向与点序按 agent 声明，禁止 router 改写。
- plan_wires 仍执行附件重算、最终兄弟 T/180° 检查；完整 after-proof 负责 body/lead/text/网表/
  NC/未声明T/页面。路径不合法必须具名拒绝，不得静默改点或 fallback 到 wire_route。
- 无有效 after-proof 的 v2 仍零写；fake apply 不因显式路径绕过原回读与保存守卫。

## ④ 交付物与验收

1. 先红：无 wirePaths 入口/未知键/非正交/错端点/未知线/与 wireRoutes 冲突均红；旧工作单不变。
2. 正例：合成 v2 旋转页由 agent 给一条两点直线和一条三/四点正交折线，plan 的 pointsAfter
   与声明逐点一致，proof 重算通过；不调用 addcomponent.wire_route 替代它。
3. 负例：缺/多点、NaN/bool、重复点、错起终点、internal/未知线、非正交、与 wireRoutes 冲突、
   move-with-group、T/180°、缺 proof 全部具名拒绝。共享 pin/附件 endpoint 不误拒。
4. fake live plan 证明 wirePaths 传递与 after-proof；fake apply 至少证明写回路径与回读一致，
   错误路径不保存。v1 和现有 700V 系列回归无新红。
5. 聚焦：新测试 + 700V3A/V3/V2/V + 037 + 700R/S1/S2/T + 053B + agentadjusted + 591 +
   540 CLI + owner/layer + doc-claims，独立 basetemp、`-n 6 --dist loadfile`，不跑全量。
6. 两项变异：①显式路径被静默改点/回退 router；②缺端点或 after-proof 校验被绕过，均先红后
   cp+SHA 恢复。主代理独立复验。
7. 证据 `evidence/700z/`：合同、first-red、plan/proof/fake、聚焦/变异日志、最终 SHA、未覆盖项。
   文档更新与 P5 应用属后续小批，本批不称 P5 或发布完成。

## ⑤ 纪律与红线

不得改 addcomponent/wire_route、ChangePlan、网表、页框、阈值、附件、文字或旧断言；
不得 skip/xfail、删改路径凑过、把手写点当自动结果、把 proof ok 当视觉通过。
相同拒因两轮无新证据、需要第二 router/新模型/真机才能继续时停止。临时文件全部保留。

## ⑥ 预算与交卷格式

一个实施子代理，显式 `opencode-go/deepseek-v4.1-flash`，最多 30 步或 25 分钟。
交回 ≤1800 字：diff、first-red、命令→汇总行、proof/fake、两变异恢复 SHA、未覆盖项。
超预算或有本批红项只能停止/未验收。主代理亲看 diff、独立变异和复跑。
