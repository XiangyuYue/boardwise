# D4 修正记录：`tools.guard` 裸调用丢 `this`（宿主加载崩溃）

- 任务：`d4-dsh-draw-workflow` 的 `fix-d4-guard-this-binding` 有界修正（沿用原 manifest，未重新 claim、未改 `.boardwise-task.json`）。
- worktree：`E:\boardwise\.tmp_wt\d4-dsh-draw-workflow`；分支：`task/d4-dsh-draw-workflow`；base：`774df9879b284ec9a98aeaaf2d5e97fe765c59b3`；修正前 HEAD：`a35d2f2699de477120d47187e677dda2cd612665`。
- 本批只改：`dsh-plugin/src/draw-tools.ts`、`dsh-plugin/tests/draw-tools.spec.ts`、重建的 `dsh-plugin/lib/draw-tools.js` 与 `dsh-plugin/lib/types/draw-tools.d.ts`，以及本记录。`dsh-plugin/src/index.ts` 不改：挂载已在 `if (gate !== undefined)` 分支内，`gate === undefined`（light fake / 缺依赖）完全不挂；`ctx.tools.register` 全程是方法调用，未新增 `tools/pre-execute` 订阅。

## 1. 根因与修正

根因：DSH 宿主 `Tools` 服务的 `guard(guard)` 是依赖 `this.guards` / `this.ctx` 的原型方法（`dsh-plugin/node_modules/@deepseek-ai/dsh-tools/lib/index.js:846-848` 为 `return this.guards.effect(this.ctx, ...)`），而 `ctx.tools` 是 Cordis `getTraceable`/`createShadowMethod` 代理（`@deepseek-ai/cordis/lib/index.js:87,121-124,1113`），靠方法调用时的接收者把影子 `this`（含调用方插件 `ctx`）送进宿主方法。旧实现先把 `tools.guard` 解构成局部变量 `register` 再裸调用，严格模式下 `this === undefined`，插件加载即 `TypeError: Cannot read properties of undefined (reading 'guards')`。原有 fake 用对象字面量箭头函数实现 `guard`，不依赖 `this`，掩盖了该生产失败形状。

修正后的挂载代码（`dsh-plugin/src/draw-tools.ts` 的 `mountDrawWorkflowGuard` 原文）：

```ts
  const tools = (ctx as { tools?: { guard?: unknown } }).tools
  if (tools === undefined || typeof tools.guard !== 'function') return undefined
  type GuardRegistrar = (
    guard: (execution: DrawWorkflowGuardExecution) => string | undefined,
  ) => () => void
  return (tools as { guard: GuardRegistrar }).guard(createDrawWorkflowGuard(sessions))
```

编译后 `dsh-plugin/lib/draw-tools.js:519` 原文：`return tools.guard(createDrawWorkflowGuard(sessions));` —— 方法调用的 MemberExpression，不再有 `const register = tools.guard` 局部变量。函数注释写明不能解构的 Cordis `Service.ctx` 原因、disposer 语义（立即移除；插件上下文销毁时由宿主 `ctx.effect` 一并清理）。`typeof tools.guard !== 'function'` 的优雅降级保留：无 `guard` 的旧宿主/轻量 fake 返回 `undefined`、不抛错、不另造 listener。

## 2. 测试形状修正（`dsh-plugin/tests/draw-tools.spec.ts`）

- 新增 `class PrototypeGuardTools`：构造函数初始化 `registered: Map`、`guards: DrawGate[]`、`guardCalls`；`register` 与 `guard` 都定义在类原型上并读 `this.registered` / `this.guards`。`guard(candidate)` 入口显式断言接收者是自己的实例且 `this.guards` 为数组（裸调用时 `this` 为 `undefined` 会立即 `TypeError`），成功时记调用数、入容器，返回**真实移除该 guard** 且幂等的 disposer。
- `registeredWithDrawGate()` 的 fake `tools` 由对象字面量箭头函数改为 `new PrototypeGuardTools()`；原两条测试（工具顺序末尾 + pre-execute 仍 2 个 listener；guard 只拦 5 个受管工具、其它工具放行、按 Session 与插件实例隔离）的断言**一行未删、未放宽**，仅是 fake 更贴近生产。
- 新增 3 条测试（vitest 用例总数 390→393 passed 口径下的 26 条 draw-tools 用例）：
  1. `mounts via a method call, keeps the plugin receiver alive, degrades without guard, and its disposer removes the guard`：直接调 `mountDrawWorkflowGuard({ tools: new PrototypeGuardTools() }, sessions)` 成功、`guardCalls === 1`、容器 1 个 guard；未开 permit 的 Session 调 `boardwise_draw_compile` 被拒、`present` 放行；`sessions.open(session)` 后本 Session 放行、跨 Session 仍拒；调用返回的 disposer 后 `guards` 为空，二次调用幂等；`{ tools: {} }` 与 `{}` 均返回 `undefined` 不抛。
  2. `the prototype fake rejects a detached bare call, so the old destructured mounting cannot pass unnoticed`：负控证明该 fake 会拒绝裸调用（`TypeError`），旧形状不能再蒙混过关。
  3. `apply mounts exactly one prototype guard with real this and keeps the pre-execute listeners at two`：走完整 `apply` 插件挂载路径（真实 Cordis `Context` + `SessionProjectionRegistry` + `SessionDataService`），`tools.guard` 收到恰好 1 个 guard、listener 仍为 2；同一 guard 未开 permit 拒 `boardwise_draw_compile`、放行 `present` / `boardwise_lceda_preflight`；调用入口 `boardwise_draw_workflow` 后本 Session 放行、跨 Session 仍拒。

## 3. Lead 探针（修复前后）

工作目录 `<worktree>\dsh-plugin`，`npm run build` 之后执行 `node E:\boardwise\.tmp_dispatch_1223\probe_d4_guard.mjs`（探针 import worktree 的 `dsh-plugin/lib/draw-tools.js`）：

| 时点 | 输出原文 | 退出码 |
|---|---|---|
| 修复前（旧 `lib/draw-tools.js`） | `MOUNT_THREW TypeError: Cannot read properties of undefined (reading 'guards')` | 0（探针捕获并打印） |
| 修复后（重建 `lib/`） | `MOUNT_OK guards=1 disp=function` | 0 |

## 4. 全套回归实测（最终恢复变异后的树）

`<worktree>\dsh-plugin`：

| 命令 | 退出码 | 原始汇总行 |
|---|---|---|
| `npm run typecheck` | 0 | `> tsc -p tsconfig.json --noEmit`（无错误） |
| `npm test`（`vitest run tests`） | 0 | `Test Files  18 passed (18)`；`Tests  393 passed | 1 skipped (394)`（较原 391 总项新增 3 条） |
| `npm run build` | 0 | `> tsc -p tsconfig.json`（无错误）；仅 `lib/draw-tools.js`、`lib/types/draw-tools.d.ts` 与源码对应变化，`lib/index.js` 未变 |
| `npm run smoke:draw` | 0 | `PASS boardwise_draw_compile: 3 candidate(s), 6 artifact(s)`；`PASS boardwise_draw_compile (page): 8 page(s), 16 artifact(s)`；`PASS boardwise_draw_lint: source=replay, exitCode=0, textReadable=false` |
| `node E:\boardwise\.tmp_dispatch_1223\probe_d4_guard.mjs` | 0 | `MOUNT_OK guards=1 disp=function` |

`<worktree>`（解释器 `E:\boardwise\.venv\Scripts\python.exe tools\swarm_task.py run-tests --repo <worktree> ...`）：

| 命令 | 退出码 | 原始汇总行 |
|---|---|---|
| `--mode focused tests/test_doc_claims.py tests/test_dsh_plugin_sync.py` | 0 | `126 passed, 2 skipped in 9.19s`；`L1 focused passed  9.91s` |
| `--mode quick tests/test_agent_governance.py` | 0 | `23 passed in 35.37s`；`L0 quick passed  36.07s` |

## 5. 变异验证（cp 备份到 `.tmp_d4fix/` + SHA-256 核对恢复）

- 修正前 `dsh-plugin/src/draw-tools.ts` 备份 `.tmp_d4fix/draw-tools.ts.orig` SHA-256：`5D29399A320A8EF9F5CF88C9FAE9981A985D4A1B450115C53511CC09BB3550C8`（与旧 HEAD 一致）。
- 修正后、变异前源文件备份 `.tmp_d4fix/draw-tools.ts.fixed` SHA-256：`7A045201528F7326EFE88FD7243036AF09DB39E04AF90C1E4C263CD8689B0402`。
- 每次变异只跑 `npx vitest run tests/draw-tools.spec.ts`（测试文件本身不动）；日志在 `.tmp_d4fix/m1.log` / `.tmp_d4fix/m2.log`（gitignored 本地产物）。

| 变异 | 对 `dsh-plugin/src/draw-tools.ts` 的语义破坏 | 变异后原始失败读数 | 恢复后 SHA-256 与读数 |
|---|---|---|---|
| M1 绑定回归 | 把 `return (tools as { guard: GuardRegistrar }).guard(createDrawWorkflowGuard(sessions))` 改回旧形状 `const register = (tools as { guard: GuardRegistrar }).guard; return register(createDrawWorkflowGuard(sessions))`（解构后裸调用） | 退出码 1；`Test Files  1 failed (1)`；`Tests  4 failed | 22 passed (26)`；4 条红均 `TypeError: tools.guard was called without its tools receiver (lost this.guards)`，栈 `guard tests/draw-tools.spec.ts:104:13 ← mountDrawWorkflowGuard src/draw-tools.ts:574:10 ← publish src/index.ts:164:5`；红项含新增 `mounts via a method call...`、`apply mounts exactly one prototype guard...` 与经 `registeredWithDrawGate` 的两条旧测试（`appends boardwise_draw_workflow last...`、`guards exactly the five managed draw tools...`） | `Copy-Item` 从 `.fixed` 还原；`.fixed` 与源文件 `Get-FileHash -Algorithm SHA256` 均为 `7A045201528F7326EFE88FD7243036AF09DB39E04AF90C1E4C263CD8689B0402`（一致）；随后最终 `npm test` 全绿：`18 passed (18)` / `393 passed | 1 skipped (394)` |
| M2 放行范围回归 | 把 `createDrawWorkflowGuard` 中 `if (!DRAW_WORKFLOW_REQUIRED_TOOLS.has(execution.name)) return undefined` 改为 `if (execution.name === 'boardwise_draw_workflow') return undefined`（对其它工具也返回拒绝） | 退出码 1；`Test Files  1 failed (1)`；`Tests  3 failed | 23 passed (26)`；3 条红均 `AssertionError: present: expected 'present: call boardwise_draw_workflow…' to be undefined`（旧 `guards exactly...` 及两条新增原型 guard 测试） | 还原后 SHA-256 同为 `7A045201528F7326EFE88FD7243036AF09DB39E04AF90C1E4C263CD8689B0402`（一致）；最终 `npm test` 同上全绿 |

变异下仍绿的说明：M1 下 `PrototypeGuardTools` 自带的负控用例（显式提取并裸调用 fake 的 `guard` 应抛 `TypeError`）仍绿，因为它验证的是 fake 形状本身；其余 22 条无关的 compile/lint/plan/CLI 传输测试在 M1 下仍绿，因为不经过 `tools.guard` 挂载。M2 下不调用 guard 的 23 条（传输、工具描述等）仍绿；与「其它工具必须放行」相关的 3 条全部变红。受管 5 工具的拒绝、入口打开本 Session、跨 Session 拒绝等断言仍由原 `guards exactly ...` 及新增原型用例承担（M1 下因挂载抛错整体变红）。

## 6. disposer 生命周期核对结论

- 宿主实现（只读核对 `dsh-plugin/node_modules/@deepseek-ai/dsh-tools/lib/index.js:846-848`）：`guard(guard)` 原文 `return this.guards.effect(this.ctx, (layer) => layer.guards.append(guard), { label: "tools.guard()" });`，docstring 明写 `@returns the effect disposer that removes this guard.`；`dsh-scope/lib/index.js:189` 的 `effect(ctx, action, options)` 把效应绑定到该 `ctx`，返回 disposer。
- 绑定链：Cordis `getTraceable` / `createShadowMethod`（`@deepseek-ai/cordis/lib/index.js:87,121-124,1113`）在读取 `ctx.tools` 的 `guard` 时给出影子方法，调用时以调用方插件 `ctx` 派生接收者；修正后的方法调用 `tools.guard(...)` 保留该接收者，因此 `this.guards` 与 `this.ctx`（调用插件上下文）都正确，guard 的效应随插件上下文卸载自动清理；同时返回的 disposer 可立即手动移除。
- 实测：`PrototypeGuardTools.guard` 在原型方法内检查 `this instanceof PrototypeGuardTools` 且 `Array.isArray(this.guards)`，返回的 disposer 从 `this.guards` 容器真实 `splice` 移除；新增用例调用 `mountDrawWorkflowGuard` 返回的 disposer 后 `service.guards` 长度由 1 变 0，再次调用仍为 0（幂等）；M1 将其改回解构裸调用时 4 条测试立即因丢 `this` 变红。

## 7. 范围与残余风险

- 仅改白名单 `allowed` 内文件；未改 `src/boardwise/**`、`contracts/**`、`tests/**` 其它文件、两份绘制文档、热文件、`package.json`、`scripts/**`、`datasheet-flow.spec.ts`、`delivery-gate.spec.ts`；未安装依赖（node_modules 为既有 junction），未切分支/未 push/未 merge main。
- 残余风险与上一轮相同：真实宿主端到端加载仍由 Lead/Integrator 在集成环境复验；peer 范围允许的旧宿主若无 `tools.guard`，仍按设计静默不挂载（无入口拒绝，不抛错）；`tools/pre-execute` 单槽与其它工具放行设计未变。
