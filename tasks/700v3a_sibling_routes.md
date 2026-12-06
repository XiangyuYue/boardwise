# 700V3A：v2 兄弟导线避让（只修旋转后的短接）

> 状态：**经接管后的主代理复验通过**。外部写者停止后冻结基线，29 passed；
> 两项独立变异先红并 cp+SHA 恢复，扩展聚焦 489 passed，最终含文档/兼容钉
> **615 passed in 23.87s**。新脚尖与兄弟路径均避让，最终 T/180° 检查有效。
> 证据：`evidence/700v3a/MAIN-REVIEW.md`。不做真机、P5、镜像或自动布局。

## ① 前因后果

700V3 工作单/CLI 实现后仍有 **9 failed / 15 passed**（主代理独立复现一致）。旋转使 R1 两脚换边，
两条 boundary 线独立 `wire_route`，后画者看不到先前 planned path，在 `(150,400)` 形成未声明 T，
proof 同时报 `netlist-partition-mismatch`，因此 plan exit 5，apply 六项未执行。after-proof 拦截正确，
不得删检查或强行 apply。原 700V3 任务禁止改布局算法，故拆这个单缺口小批。

今晚用户希望收口绘图主线，但不能降发布闸。本批只让 v2 的兄弟路径互相可见并检查最终 T/共线；
不扩路由梯、不追求全局最优，找不到合法路就拒绝。

## ② 当前树状态

- HEAD `80d31f2`，混合未提交；701A 已收口，其 hunt/install-skill hunk 全部保留。
- 当前 SHA：`moveblock.py=B6D6A427B1840CAB87AD5B65CAA8A4EB2CE3A7E68873872BFF947824A48EB53D`、
  `cli.py=D1D7A0C2883F487DDF61026E98D1B431050C019467781D9F3D126D392E485246`、
  `agentadjusted.py=94D854972868773A04A72E7FCBE71945F25FA121E06DB1DE8669C9F0CBFF8BB2`、
  `changeplan.py=1BCA9693…5362`（只读）。
- 备份 `.tmp_700v3a/baseline/`；700V2 离线 342 passed 已验收，700V3 first-red 21/2 与当前 9/15 均有日志。
- 700V3 生产实现属本线；其它未提交改动禁触。

## ③ 文件域与禁触清单

只允许：修改 `src/boardwise/engines/moveblock.py` 的 v2 `plan_wires` 与必要私有helper；
新建 `tests/test_700v3a_sibling_routes.py`；写 `.tmp_700v3a/**`、`evidence/700v3a/**`、`.tmp_pt_700v3a*`。
禁止改 addcomponent/cli/agentadjusted/changeplan/readability/其它 tests/docs/P5/701A/700A–V3 证据。
禁止 git、删除/移动、自动清理、daemon/bridge/EDA/native、全量、额外线代理/workflow、路由梯。

## ④ 交付物与验收

1. 先新增会失败的因果测试：①直接复用 700V3 `_rotation_plan` 的 R1 旋转夹具，要求 plan exit0、
   proof ok；②monkeypatch 返回会相 tee 的路径时必须在 plan_wires 返回前拒绝，不靠 after 兜底。
2. v2 每次 route 时把此前 `moves` 的新路径作为障碍：不同/相同网都不得在非共享端点形成 T；
   两条线共享真实 pin/附件 endpoint 合法，不得误拒。v1 不传新分支，路径与调用序完全不变。
3. 最终 v2 moves 逐对检查非共享端点 T 与 180° 共线；straight/keep 路径也覆盖。不得把 90°
   无结点交叉误报成短接。无合法路时保留 MoveRefused，不新增搜索梯。
4. 聚焦：新测试 + 700V3 + 700V/V2 + 037 + 700R/S1/S2/T + 053B，独立 basetemp、
   `-n 6 --dist loadfile`，不跑全量。目标：700V3 从 9 failed 降为 0，其它既有测试无新红。
5. 至少两项变异：①后续路径不再携带 planned sibling obstacles；②最终 T/共线检查移除，均先红后
   `cp` 恢复 SHA。主代理独立复验并继续 fake apply。
6. 证据 `evidence/700v3a/`：first-red、plan/proof、聚焦与变异日志、最终 SHA、未覆盖项。
   本批只证明 v2 planner，不称 fake apply/整个 shared/P5 已完成。

## ⑤ 纪律与红线

不得改 addcomponent/wire_route、网表、阈值、页框、附件、旧断言或 hide/skip/xfail；
不得用固定一个合法坐标替代生产路由，不得让合法共享 pin 变成拒绝，也不得让 90° 诊断变成硬短接。
相同拒因两轮无新证据、需要改第二生产文件或路由梯才能继续时停止。临时文件全部保留。

## ⑥ 预算与交卷格式

一个实施子代理，显式 `opencode-go/deepseek-v4.1-flash`，最多 25 步或 20 分钟。
交回 ≤1600 字：diff、first-red、命令→汇总行、两变异恢复 SHA、未覆盖项。超预算/有本批红项
只能停止/未验收。主代理亲看 diff、独立变异和复跑。
