# Agent 绘制原理图快速入门

**先画图，不默认改引擎。** 先回答“读者要沿哪条线看懂电路，哪些器件依附在这条线上？”
例如，资料确认两只电阻串联分压、中点并电容到地时，把两只电阻排成主链，电容放在抽头旁。
看图时应能顺着电阻读到地，也能看清电容接在哪个节点。不要让编译器按位号猜谁是下臂。

## 必须先走统一入口

**注意：`boardwise_draw_workflow` 目前未合入 `main`、在 `main` 的 DSH 工具面中不可用**（实现仍在本地 WIP 分支
`wip/dsh-draw-workflow-unfinished`，2026-12-22 核对 `main` 的 `dsh-plugin` 未注册它，「未先调用即拒绝专用工具」
的前置闸也未在 `main` 生效）。因此在当前 `main` 上，DeepSeek Harness（DSH）会话**不要首调它，也不要把没调它
当成入口闸报错**：先逐项实际打开阅读本仓库 `boardwise` / `boardwise-draw` skills、本文及下文列出的手册与规格文件，
再直接用 `main` 已注册的离线绘制工具（下表 `boardwise_draw_*` 等已注册项）配合 `boardwise_bridge` 只读动作进入绘制。
Kimi 和其它 harness 按相同文件清单阅读。仅当 `boardwise_draw_workflow` 出现在当前会话工具清单中时，才先调用它并按
其返回的 `requiredReading` 补齐阅读。

| 阶段 | 首选工具 | 要确认的结果 |
|---|---|---|
| 电气事实 | `boardwise_draw_v4_facts`、`boardwise_draw_explain` | 器件、脚号、网成员和未证明项；不靠旧图猜连通 |
| 符号 | 实测 `SymbolProfile` | C 号、脚位几何、姿态、文字锚与量法；缺测时停在受阻 |
| 画法 | Agent 整理 `PresentationSpec` | 按功能分组，明确核心、主链、附件和读向；先画模块，按实际内容定框，再排页 |
| 候选 | `boardwise_draw_compile` | 读完整返回值、拒因、候选预览，并核对功能拓扑和 P7 视觉检查 |
| 计划 | `boardwise_draw_plan` | 对保存的候选做离线预检；通过不代表写入或视觉通过 |
| 原生核验 | `boardwise_bridge` 只读动作；若当前 DSH 注册了 `boardwise_lceda_*`，优先使用对应只读工具 | 活页身份、保存后网表、原生渲染与 DRC 事实 |
| 离线复查 | `boardwise_draw_lint` | 对同一页的 geometry/render 回放；缺 netlist 时明确披露电气谓词未运行 |

当前 DSH 绘制面没有原理图 apply 工具。只完成事实读取、compile 或 plan 时，回执只能写“待验证”或“受阻”，
并列出缺少的原生写入/回读环节。任何工具不在当前会话工具清单中，都记录为工具缺口，不猜工具名。

### P7 图面检查

依据 [样式规格中的 P7 拒收清单](schematic-style-spec.md#p7-用户拒收清单)，逐岛检查标签数量与边界、
整流桥的输入输出方向、反激主功率链和反馈、成对地旗、连接器排列、电阻支路折线，以及 5V→3.3V 的
输入/稳压/输出顺序和岛间距离。遮住页名与岛名后，独立读图者仍应能指出功能拓扑和能量流向。

先从源网表列出必须顺着实线读通的路径。以反激为例，指明原边开关接变压器的哪只脚、副边如何接整流管和输出电容、分压中点如何接基准与光耦。把要用实线连接的器件归入同一功能岛，在 `PresentationSpec` 写出阅读顺序。分岛决定岛内如何走线，同一张图页可以放多个岛。[绘制专项 SOP](../.agents/skills/boardwise-draw/SKILL.md)

## 准备符号与输入

准备电气连接 `CircuitSpec`、画法 `PresentationSpec` 和实测符号库 `SymbolProfile`。按立创 C 号核对器件、脚号、允许姿态和测量来源。遇到 `notForDrawCompile: true` 的资料或缺测符号，先补实测。

在任务授权的临时测试页用 `sch.place_component` 放一颗该 C 号的器件，记下放置原点、姿态和返回的图元 ID。用这个 ID 调 `sch.component_pins` 读脚号、脚尖和引线长度，用 `sch.geometry` 的 `bboxIds` 读本体。把几何换算至符号局部坐标，在 `source` 记录页、料号、姿态和量法，按本次探针 ID 清理。批量采集命令仍在排期。[实测符号库示例](draw.md#measured-symbol-profiles) · [Bridge 动作参数](bridge.md#4-action-catalogue) · [工具化排期](../tasks/draw-line.md)

## 先在原框离线编译

在仓库根目录运行这个 PowerShell 示例。三个输入随仓库提供，命令把候选和回执写入本地目录。

```powershell
$spec = 'blocklib/specs/flyback_uc3845'
$run = '.tmp_draw_quickstart'
New-Item -ItemType Directory -Force -Path $run | Out-Null
boardwise draw compile --circuit "$spec.circuit.json" --presentation "$spec.presentation.json" --profiles "$spec.library.json" --page-box 0,0,1170,825 --out "$run/candidates" --json "$run/compile.json"
```

读 `ok`、候选和 `failures`。退出 5 时先读拒因，只将诊断图用于定位。下表来自当前工作树中 Test V4 反激的不同试验阶段。已装的 DSH 插件 `0.6.5-beta.700an.2` 绑定独立后端，用 DeepSeek 绘制时先核对后端版本和该次调用返回的回执。[本机 beta 安装记录](../tasks/700ap_dsh_beta.md)

| 看到什么 | 下一步 |
|---|---|
| 声明的侧接姿态会盖住别的接线脚 | 核对中点、宿主脚和实测姿态。摆位器在指定侧依次检查允许姿态；全被挡住时按回执中的两只脚调整支路。 |
| 岛内导线穿体，同时交叉超限 | 回执先给硬错数及首项对象，再给样式超限的读数。按 `segments[i]` 找网，按 `parts[位号]` 找受影响器件，先查线从哪里出脚。 |
| `top by 24.5 units (islands 'sense', 'compensation')` | 两个岛并列到达上沿。保留真实页框与标题栏，在同页复核两个岛及相邻功率岛的布局。确需分页时记录功能边界和实际冲突。 |

对已有图做局部移动时，通过 `draw move-propose` 生成工作单，再交给 `edit plan --move` 检查适用条件。按计划重验连接并预览。[已支持的局部调整](draw-agent-assets.md) · [混合拒绝回执](../evidence/draw-mixed-refusal/REPORT.md) · [同页越界回执](../evidence/draw-overflow-reading/REPORT.md)

图不对，先查意图是否写清、所用操作是否适用。对比时保留同输入首稿，补充意图后的结果另列，局部调整记为 `agent-adjusted`。只有现有工具确实无法表达或执行所需画法，才带着具体输入、预期和实际结果[另开开发任务](../tasks/draw-line.md)。

## 绑定目标页、落图和验收

以下是单模块首选候选的分步示例。将 `$project` 和 `$page` 设成任务书点名的测试工程和目标页 UUID，`$circuit`、`$presentation`、`$profiles` 设成该任务的三个输入文件路径，`$run` 设为本次新建的输出目录。每行成功后再执行下一行。

```powershell
boardwise bridge status
boardwise bridge call --read-only --action doc.list --project $project
boardwise draw preflight --project $project --page $page --json "$run/preflight.json"
boardwise draw compile --circuit $circuit --presentation $presentation --profiles $profiles --preflight "$run/preflight.json" --out "$run/candidates" --json "$run/compile.json"
boardwise draw plan --circuit $circuit --presentation $presentation --profiles $profiles --preflight "$run/preflight.json" --candidate 0 --project $project --page $page -o "$run/plan.json"
```

先核对 `doc.list` 的焦点工程和页特征，再用预检回执绑定该页的实测图幅、位号池与写授权。落图前核对首选候选的逐脚连接、实线和预览图。缺料号时按计划拒因核实器件，可向 `draw plan` 传 `--lcsc 位号=C号`。下列两步适用于已获写授权、上述检查通过的目标页。[真机身份纪律](../.agents/skills/boardwise/SKILL.md) · [绘制手册](draw.md)

```powershell
boardwise draw apply "$run/plan.json" --project $project --page $page --circuit $circuit --presentation $presentation --profiles $profiles --layout "$run/candidates/cand1.layout.json" --render "$run/native.png" --json "$run/apply.json"
boardwise draw lint --project $project --page $page --json "$run/lint.json"
```

检查 apply 的逐脚、网表及页面回读，查看 `export.render` 生成的同页原生图，并核对 lint 的 findings 与 skipped。让另一位读图者从符号和导线辨认电路、指出主功率链与反馈的方向。只有机检、逐脚和独立视觉都通过才能交付。多模块页使用手册「The compiled page」所列的 `candN.page.json`。[回读与渲染](draw.md#the-acceptance-image-is-a-document-render) · [lint 的斜线与交叉阈值](draw.md#live-lint-thresholds)

## 给用户的回执

写明目标页、实际工具和状态、已验证的连接、视觉所见、剩余问题及下一步，附本次报告。**五岛候选待验证**：Test V4 原框内 compile/plan 都退出 0，44/44 声明脚连通。输出电容 C11.1 到取样电阻 R7.1 仍需看旗标跳读。19 件中 14 件有已核实的符号图元，绕组和整流方向仍难以从预览辨认。

**四岛试验的回执示例**：「Test V4 P11 离线受阻。compile/plan 都退出 5；诊断布局 44/44，C11.1 到 R7.1 已能沿实线追踪。SEC_SW 仍穿 C11，LED_K 仍穿 R7，两处导线压字。电流取样与补偿两岛均超出上沿 24.5。下一步先在原框修这两条线，再核同一候选的整页摆放与原生图。现场 P11 未改。」[逐脚、实线负控与盲读记录](../evidence/draw-sample-review/REPORT.md)
