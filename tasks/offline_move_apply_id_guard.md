# 离线 move apply 结构 id 拒绝锚（发布前小修）

## ① 前因后果

发布前审计 `evidence/draw-offline-move-audit/REPORT.md` L1 证明：离线 plan 的三个 source 键全删后，`_offline_plan_statement()` 返回空串，`_cmd_edit_apply` 会继续到 `_open_cli`。若计划无 wireOp 且位号/姿态与活页相同，不能依赖后续 host id 或页守卫必然失败。原测试把全删键列为威胁模型外，主审决定把边界收紧：布局结构 id 本身就是不可删除的来源事实。

## ② 当前树状态

- HEAD `d2626046347fd7dd2874c131c0236ef1793886f6`，混合未提交；不得覆盖其他 hunk。
- 离线 move 引擎与 CLI 已完成，受影响测试 396 passed。
- `cli.py` 当前 `_offline_plan_statement` 只检查 `source.mode` / `source.idKind` / `source.evidenceSchema`；`tests/test_offline_move_plan.py` 的全删键测试当前期望继续到 bridge。
- 全量 pytest 正在独立任务运行，本小批必须等它结束后再改生产/测试。

## ③ 文件域与禁触清单

只允许：
- `src/boardwise/cli.py`（`_offline_plan_statement` 增加结构 id 检查）
- `tests/test_offline_move_plan.py`（全删键改为拒绝，新增无 wireOp 负例）
- `docs/draw.md`、`docs/draw-agent-assets.md`（把三来源键与结构 id 的拒绝边界写一致）
- `tests/test_doc_claims.py`（对应机器声明钉）
- `evidence/draw-offline-move-apply-guard/`

禁触其它生产、fixtures、合同、既有 evidence、LCEDA、SEC_SW、共享算法。零 git、零删除、零真机/daemon/apply 实际写、零全量。

## ④ 交付物与验收

- 在原三锚之外，递归检查本计划的 part moves 与 wireOps：`primitive_id` 以 `layout:part:` 或 `layout:seg:` 开头即返回对应拒绝语句；只要任一锚命中，`_cmd_edit_apply` 必须在 `_open_cli` 前 exit 5。
- 不接受 label/flag 布局 id 作为执行目标；若现有计划模型可含这些操作，也一并拒绝其 `layout:label:` / `layout:flag:` 前缀。不得扫描普通文本/理由，避免误报真实器件值；只检查结构化 id 字段。
- 原三锚及“无离线事实的普通 host 计划不被此闸拦截”行为保持不变。
- 全删 source 键 + 无 wireOp + 合法 designator 的计划仍必须拒绝；普通 host primitiveId 不含这些前缀时不能被误伤。
- 跑新测试 + 182 move/agent 基线 + owner/layer + CLI/doc 受影响集合，basetemp `.tmp_pt_offline_apply_guard`。
- 至少一处独立变异：屏蔽结构 id 检查 → 全删键负例红；cp+SHA 恢复。保留原三锚独立负控。

## ⑤ 纪律与红线

零 git 写、零删除、零 restore/checkout、零调参凑过、零 skip/xfail、零真实 apply。不得把后续 host 失败当作本闸替代品，不得修改既有断言来保留“全删可绕过”。

## ⑥ 预算与交卷格式

一个实现代理最多 20 步/15 分钟；交卷写实际文件/SHA、命令→汇总→exit、变异红/恢复、普通 host 负控和未覆盖项。主代理独立复验后才可纳入发布候选。
