# D4 收口报告：DSH boardwise_draw_workflow 工作流与前置闸

- 任务：`d4-dsh-draw-workflow`（builder；父蜂群 D4 二选一中的「修 WIP 8 个 listener/工具顺序合同失败」）
- worktree：`E:\\boardwise\\.tmp_wt\\d4-dsh-draw-workflow`；分支：`task/d4-dsh-draw-workflow`
- base_sha：`774df9879b284ec9a98aeaaf2d5e97fe765c59b3`（最新本地 main，含 v0.6.9-rc.2 修复）
- 含 Lead 预置 seed commit：`7547528`（`chore(d4): seed draw workflow WIP changes onto current main base`，来自本地 WIP `72ab94d` 的 6 文件，排除 `PROGRESS.md`）
- 本报告与 commit 区间：`774df98..HEAD`，HEAD 为加入本报告与收口产物的本分支末次提交；最终 `head_sha` 见 `closeout` JSON（`.tmp_closeout.json`）

## 1. 基线实测（改动前，seed 叠加后的树）

工作目录 `<worktree>\\dsh-plugin`：

| 命令 | 退出码 | 原始汇总行 |
|---|---|---|
| `npm run typecheck` | 0 | `> tsc -p tsconfig.json --noEmit`（无错误） |
| `npx vitest run` | 1 | `Test Files  4 failed \| 14 passed (18)`；`Tests  8 failed \| 381 passed \| 1 skipped (390)` |

8 个失败与 WIP `72ab94d` 记录的分类逐项一致（通过数 372→381 是叠加最新 main 后新增测试所致）：

1. `tests/datasheet-flow.spec.ts > 701B registration > keeps the tool order and the one pre-execute slot, and freezes version 1` — `expected 3 to be 2`
2. `tests/datasheet-flow.spec.ts > 701B no needs_datasheet: the old finalize behaviour > never touches another tool, including the hunt that could satisfy it` — 对 `boardwise_draw_compile` 返回 `deny` 而非 `allow`
3. `tests/delivery-gate.spec.ts > present delivery gate: registration contract > mounts the listener only when fs, workingDirectory and the projection registry exist` — `expected [ 'tools/pre-execute' ] to not include 'tools/pre-execute'`
4. `tests/projection-async.spec.ts > session projections: the awaitable 0.2.2 registration > keeps the tool order and publishes the delivery gate only after the handle is ready` — `TOOL_ORDER` mismatch
5. `tests/projection-async.spec.ts > ... > publishes nothing while a later projection is still registering, then publishes once` — `TOOL_ORDER` mismatch
6. `tests/projection-async.spec.ts > session projections: the 0.2.1 synchronous registration is unchanged > publishes the whole order synchronously and returns no promise from apply` — `TOOL_ORDER` mismatch
7. `tests/projection-async.spec.ts > ... > still mounts the finalize tool on a light fake and fails loudly without a projection` — `TOOL_ORDER` mismatch
8. `tests/review-stage-gate.spec.ts > 541R3 registration: both gates on one waterfall > keeps the tool order and mounts the stage gate beside the present gate` — `TOOL_ORDER` mismatch

Python 基线（`<worktree>` 下 `swarm_task.py run-tests`；主仓 `.venv` 仅作解释器）：

| 命令 | 退出码 | 原始汇总行 |
|---|---|---|
| `--mode focused tests/test_doc_claims.py tests/test_dsh_plugin_sync.py` | 0 | `126 passed, 2 skipped`（doc_claims 119 passed/2 skipped + sync 7 passed），`L1 focused passed` |
| `--mode quick tests/test_agent_governance.py` | 0 | `23 passed`，`L0 quick passed` |

Python 基线无红；未修改 `tests/test_dsh_plugin_sync.py`。

## 2. 根因

1. **额外 listener + 无条件挂载**：WIP 在 `registerDrawTools(ctx)` 里直接 `ctx.on('tools/pre-execute', ...)`。现有 `index.ts` 的 `publish()` 已把 present 交付闸（监听器 1）与 stage/datasheet 组合闸（监听器 2）挂在同一 waterfall 上；WIP 让 `tools/pre-execute` 变成 3 个 listener，且即使 light fake ctx 没有 `fs` / `workingDirectory` / `sessionProjections`（此时 `gate === undefined`，既有闸约定不挂载）也会挂上自己的 listener。
2. **工具顺序插队**：WIP 在 `registerDrawTools` 一开始就注册 `boardwise_draw_workflow`，它落在 `boardwise_draw_compile` 之前、下标 11，所有旧工具下标后移，违背项目「旧工具相对顺序/下标不变、新工具往后追加」合同。
3. **关键约束冲突（决定不能把 draw 拒绝放进 pre-execute）**：不可修改的 `tests/datasheet-flow.spec.ts` 的 `never touches another tool`（第 456–468 行）用**未调用 workflow 的新 Session** 直接驱动 `h.chain`（两个 pre-execute listener 的组合），并把 `['boardwise_draw_compile', { circuit: 'x' }]` 列为必须 `allow` 的项。只要 draw 拒绝位于该 pre-execute 组合链上，`boardwise_draw_compile` 必然被拒，该原文件测试就必红（WIP 基线第 138–159 行即此失败）。因此根因不是 listener 数量本身，而是选错了流水线阶段。
4. **状态隔离**：WIP 的 `WeakSet` 原本就在 `registerDrawTools` 闭包里、不是模块级，但和 listener 绑在一起。修复后把 permit 抽成每个插件实例自有的 `DrawWorkflowSessions`（闭包内 `WeakSet<object>`，键为 Session 对象身份），跨 Session、跨插件实例均不共享。

## 3. 修复方式

- `dsh-plugin/src/draw-tools.ts`：
  - 删除 WIP 的 `ctx.on('tools/pre-execute', ...)` 与 `registerDrawTools` 内提前注册的 workflow 工具。
  - 新增 `createDrawWorkflowSessions()`（每实例闭包 `WeakSet`）、`createDrawWorkflowGuard(sessions)`（纯函数：名称不在 5 个目标工具内立即返回 `undefined`；已在本 Session 调过入口返回 `undefined`；否则返回 `boardwise_draw_workflow` 先调指引，含无 Session 时也不放行）、`registerDrawWorkflowTool(ctx, sessions)`（只注册工具并把成功调用记入该 Session）、`mountDrawWorkflowGuard(ctx, sessions)`（仅当 `ctx.tools.guard` 为函数时注册单调 guard，返回其 disposer）。
  - **入口闸改为 DSH 的单调 `tools.guard`**：宿主在 `tools/pre-execute` 决策为 allow 后、tool body 前调用 `checkGuards`（已核对 `dsh-plugin/node_modules/@deepseek-ai/dsh-tools/lib/index.js:846-858`：string 返回被规范成 `{ reason }` 的拒绝，后续 listener 无法翻案）。它不占用 `tools/pre-execute` waterfall，因此 listener 仍为 2（`present` + stage/datasheet），且不改 stage/datasheet 对 `tool/result` 的既有语义；guard 只读内存 permit，不写 session log、不消费错误结果。
- `dsh-plugin/src/index.ts`：
  - `publish()` 末尾、工具顺序最后注册 `boardwise_draw_workflow`（`registerDrawWorkflowTool`），旧 23 个工具下标全部不变。
  - `mountDrawWorkflowGuard` 与既有 `ctx.on(REVIEW_STAGE_EVENT, gate)` 放在同一个 `if (gate !== undefined)` 分支：依赖不齐（`gate === undefined`）或 light fake 没有 `tools.guard` 时都不挂载任何东西。
- `dsh-plugin/tests/draw-tools.spec.ts`：WIP 测试 harness 改为按真实服务构造（Cordis `Context` + `SessionProjectionRegistry` + `SessionDataService` + `fs`/`workingDirectory`，`tools.guard` 捕获 guard）；新增两条测试钉住：① 工具顺序 = 旧 23 个原序 + `boardwise_draw_workflow` 末尾，且 `tools/pre-execute` 仍为 2 个 listener；② guard 只拒 5 个目标工具、其它工具（含 `present` / `boardwise_parts_hunt` / `boardwise_checkup` / `boardwise_review_finalize` / `boardwise_bridge` / `boardwise_lceda_preflight` / `boardwise_draw_workflow`）未调入口也立即放行、无 Session 也被拒、入口只解锁本 Session、第二插件实例不认第一实例的 permit。
- `dsh-plugin/tests/register.spec.ts`：仅把 `boardwise_draw_workflow` 的期望从下标 11 移到末尾（并补回 `STRUCTURED_TOOLS` 成员）；其余断言未削弱。
- `dsh-plugin/tests/projection-async.spec.ts`（仅 2 行 + 注释，逐行理由）：第 56 行注释补「官方 CLI 工具，然后追加的 workflow 入口」；第 80–81 行 `TOOL_ORDER` 常量末尾追加 `'boardwise_draw_workflow'`。该常量是全部已注册工具的完整列表，所有旧工具顺序与 `BEFORE_FINALIZE = TOOL_ORDER.slice(0, 7)` 均未动。
- `dsh-plugin/tests/review-stage-gate.spec.ts`（仅 1 行）：第 435 行完整列表字面量末尾追加 `'boardwise_draw_workflow'`；旧工具顺序、两条 listener 计数（2/2）与 stage 行为断言均未动。
- `tests/datasheet-flow.spec.ts`、`tests/delivery-gate.spec.ts`：**原文件零改动**且通过。
- `dsh-plugin/src/net-queries.ts`：保留 seed 带来的 `boardwise_draw_explain` 描述更新（调用入口提示），未再改。

## 4. 最终实测（恢复变异后统一 build + test）

| 命令（`<worktree>\\dsh-plugin`） | 退出码 | 原始汇总行 |
|---|---|---|
| `npm run typecheck` | 0 | `> tsc -p tsconfig.json --noEmit`（无错误） |
| `npm test`（即 `vitest run tests`） | 0 | `Test Files  18 passed (18)`；`Tests  390 passed \| 1 skipped (391)` |
| `npm run build` | 0 | `> tsc -p tsconfig.json`（无错误）；仅 `lib/draw-tools.js`、`lib/index.js`、`lib/net-queries.js`、`lib/types/draw-tools.d.ts` 4 个 lib 文件内容变化（其余 lib 被 tsc 重写但字节与 HEAD 相同，提交前仅刷新 stat，不产生 diff） |
| `npm run smoke:draw` | 0 | `PASS boardwise_draw_compile: 3 candidate(s), 6 artifact(s)`；`PASS boardwise_draw_compile (page): 8 page(s), 16 artifact(s)`；`PASS boardwise_draw_lint: source=replay, exitCode=0, textReadable=false` |

Python（`<worktree>`）：

| 命令 | 退出码 | 原始汇总行 |
|---|---|---|
| `run-tests --mode focused tests/test_doc_claims.py tests/test_dsh_plugin_sync.py` | 0 | `126 passed, 2 skipped`；`L1 focused passed` |
| `run-tests --mode quick tests/test_agent_governance.py` | 0 | `23 passed`；`L0 quick passed` |

## 5. 变异验证（`cp` 备份 + SHA-256 还原，源文件 `dsh-plugin/src/draw-tools.ts`）

原始与每次恢复后的 SHA-256 均为 `5D29399A320A8EF9F5CF88C9FAE9981A985D4A1B450115C53511CC09BB3550C8`（备份文件同值）。每次变异后只跑 `npx vitest run tests/draw-tools.spec.ts` 以控制机器负载。

| 变异 | 语义破坏 | 变异后原始失败读数 | 恢复后读数 |
|---|---|---|---|
| M1 | `createDrawWorkflowGuard` 的 permit 判断短路为恒 `return undefined`（恒放行） | `Test Files  1 failed (1)`；`Tests  1 failed \| 22 passed (23)`；红：`guards exactly the five managed draw tools ...`（未调入口的 5 个目标工具不再被拒） | SHA 一致；`Test Files  1 passed (1)`；`Tests  23 passed (23)`，exit 0 |
| M2 | `createDrawWorkflowSessions` 把 `WeakSet` 换成实例级布尔，去掉按 Session 身份隔离 | `Test Files  1 failed (1)`；`Tests  1 failed \| 22 passed (23)`；红：`guards exactly ...`，`AssertionError: boardwise_draw_compile: expected undefined to deeply equal Any<String>`（B Session 被 A 的调用放行） | SHA 一致；`Test Files  1 passed (1)`；`Tests  23 passed (23)`，exit 0 |
| M3（附加） | 去掉「非目标工具立即放行」：guard 对其它工具也返回拒绝文案 | `Test Files  1 failed (1)`；`Tests  1 failed \| 22 passed (23)`；红：`guards exactly ...`，`AssertionError: present: expected 'present: call boardwise_draw_workflow…' to be undefined` | SHA 一致；`Test Files  1 passed (1)`；`Tests  23 passed (23)`，exit 0 |

变异下仍绿的相关断言说明：`datasheet-flow.spec.ts` 的 `never touches another tool` 与 `delivery-gate.spec.ts` 的挂载契约在 M1/M2/M3 下仍绿，因为它们的 fake `ctx.tools` 没有 `guard` 方法，按设计不挂载 draw guard；「其它工具不受影响」的因果证据由 `draw-tools.spec.ts` 新增的 `guards exactly ...` 在 M3 变红承担，「跨 Session 隔离」由同一测试在 M2 变红承担。`tests/draw-tools.spec.ts` 中其余 22 条（工具描述、compile/lint/v4-facts 传输）在 M1–M3 下不承重，属既有测试。

## 6. 文档与 Python 测试钉

- `docs/draw-agent-quickstart.md`「必须先走统一入口」：删除「未合入 main / 不要首调它」的过期断言，改为任意部署状态都成立的指引——当前会话工具清单存在 `boardwise_draw_workflow` 时先调它并按 `requiredReading` 补齐阅读；会话未注册该工具（旧插件）时不把缺工具当入口闸报错，直接从 skills、本文与下文手册进入并用已注册离线 `boardwise_draw_*` 工具；保留 `boardwise_draw_workflow` 与 `没有原理图 apply 工具`，未新增任何指向 `evidence/` / `outputs/` / `.tmp*` 的 Markdown 链接。
- `docs/draw-agent-assets.md`「**DSH 绘制入口与同会话闸**」行：保留标题、三个实现/测试链接与回填符号；能力列改为「追加在工具顺序末尾、由 `tools.guard` 单调拒绝且只拦 5 个目标工具、不新增 `tools/pre-execute` listener、其它工具直接放行」；边界列写明「只证明本 Session 调过，不证明读懂，也不约束阶段顺序或证明已落图；闸态按实例与 Session 隔离；DSH 没有原理图 apply 工具」。
- `tests/test_doc_claims.py`：保留 WIP `test_draw_workflow_entry_binds_docs_tools_and_p7_visual_checks` 的 source 字符串检查与 P7 拒收清单断言，新增 `"tools.guard"` 源符号检查以及 quickstart 新口径的正向断言（`当前会话的工具清单`、`requiredReading`、`未注册该工具`）；未新增任何「未合入 main」「不要首调」类字面量钉，未删 P7 断言。两份 SKILL 由 Integrator 按其同步流程修改，替换原文与建议新段落见 `INTEGRATOR-NOTE.md`。

## 7. 范围、禁触与残余风险

- 仅改白名单内文件：`dsh-plugin/src/{draw-tools.ts,index.ts}`、`dsh-plugin/tests/{draw-tools,register,projection-async,review-stage-gate}.spec.ts`、`dsh-plugin/lib/{draw-tools.js,index.js,net-queries.js,types/draw-tools.d.ts}`、`docs/draw-agent-assets.md`、`docs/draw-agent-quickstart.md`、`tests/test_doc_claims.py`、`docs/verification/d4-dsh-draw-workflow/{REPORT.md,INTEGRATOR-NOTE.md}`。
- 未改 `src/boardwise/**`、`contracts/**`、`tests/test_dsh_plugin_sync.py`、`PROGRESS.md`、`AGENTS.md`、两份 `SKILL.md`、`dsh-plugin/package.json` / lock、`dsh-plugin/scripts/**`、`.gitignore`；未新增 Python CLI verb，未接自动调度、未加原理图 apply 工具，未跑真机、未 push / merge main。
- 残余风险：① `tools.guard` 存在于当前安装的 `@deepseek-ai/dsh-tools@0.3.0-rc.1`；插件 peer 范围仍允许较老的 0.2.x，那些宿主没有 `guard` 方法时 `mountDrawWorkflowGuard` 静默不挂载，工具仍注册但无入口拒绝（未在旧宿主实测，按规则未改 `package.json` 版本/peer）。② 未在真实 DSH 宿主端到端点过 `tools.guard`，只以真实 `dist` 宿主实现静态核对 + 单测 fake tools.guard 证明；smoke 为离线 CLI 真进程，不覆盖 guard。③ `tests/datasheet-flow.spec.ts` 永不触及 draw guard 是设计使然（其 fake tools 无 `guard`），若未来该 harness 补齐 `tools.guard`，其 `never touches another tool` 中 `boardwise_draw_compile` 项需重新裁定与「未调入口即拒」的冲突。④ `lib/` 用当前 TypeScript 7 重新构建，git 只显示 4 个 lib 文件内容变化，其余 `lib` 文件 mtime 变化但 blob 与 HEAD 相同，提交前只做 stat 刷新。
