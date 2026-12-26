# G04 给 Integrator 的文档接入建议片段（本 Worker 未改任何共享热文件）

> 本文件供主代理 / Integrator 审核后单写合入使用。所有 Worker 未修改的共享文件（两份 `boardwise-draw` SKILL、`AGENTS.md`、`docs/handoff.md`、`tasks/TASKMAP.md`、`tasks/draw-line.md`、`docs/draw-agent-assets.md`、`docs/draw.md`、`docs/draw-development-process.md`）均在此只给「插入位置 + 建议原文 + 依据」，由 Integrator 单写并保持两份 SKILL 逐字节一致。

## 1. `.agents/skills/boardwise-draw/SKILL.md` 与 `.kimi-code/skills/boardwise-draw/SKILL.md`（2–4 行指引原文，两份必须逐字节同步）

### 建议插入位置 A（推荐）
- 文件「绘制会话的统一入口与调用顺序」小节末尾（现行主链段之后、`## 0-pre.` 之前；合入 GOV1 后该节含「一张图一个责任子代理」条目，放在该条目之后或节末均可）。

### 建议原文（4 行）

```markdown
- **一图一子代理通用作业 SOP 与模板**：责任绘图子代理拿到陌生题从 01 需求冻结到 02 落图、看图自纠错与交提交的通用方法与六节派单合同见 [`docs/draw-agent-workflow.md`](../../docs/draw-agent-workflow.md)（相对 SKILL 文件位置调整链接，或直接写行内代码路径 `docs/draw-agent-workflow.md` 以免 install-skill 外部死链）。
  配套 5 个通用占位模板在 `docs/draw-agent-templates/`（`design-intent`、`symbol-pin-evidence`、`drawing-plan`、`visual-selfcheck`、`drawing-submission`），只含方法与交接字段、不含题型答案；流程 `design-intent.json` 不是 `draw compile --intent` 的生产输入。
  从零落图按 G02/G03 实测边界选路（当前单活页首选受控 `preflight → compile → plan → apply` 草稿再 `agent-adjusted` 精修；`agent-adjusted`/`move` 不能从白纸起图；纯离线从零建 `.eprj3` 容器与 `.esch2` 构件存在第一公里断点），详见该手册 §5 与 §5.8。
  它只补充作业步骤与模板，不改变本 SKILL 的分岛/成对/旗标/三关裁决；Worker 与责任绘图子代理只读使用，SOP/SKILL 更新仍由 Integrator 单写。
```

> **Integrator 注意（重要，避免安装包死链）**：`tests/test_doc_claims.py` 的 `test_skill_md_referenced_docs_are_shipped_not_pointed_at_air` 会检查 `.kimi-code/skills/boardwise/SKILL.md` 里出现的 `docs/*.md`（正则 `docs/[A-Za-z0-9._-]+\.md`，针对通用 boardwise SKILL）；`boardwise-draw` 的 `test_the_draw_skill_pointers_resolve` 只要求 `docs/*.md`/`tasks/*.md` 在仓库存在。但 `install-skill` 外部安装时 `docs/` 不一定随包安装——**SKILL 里建议写行内代码路径 `docs/draw-agent-workflow.md` 与 `docs/draw-agent-templates/`**（仓库内必读时文件在场，外部安装时只作可选指引），不要写成 Markdown 相对链接。上方第一行建议合并为单行纯行内代码写法，净版 4 行如下（推荐直接用这版）：

```markdown
- **一图一子代理通用作业手册与模板**：责任绘图子代理从 01 需求/脚号冻结到 02 落图、看图自纠错与交提交的通用作业步骤、路径选择表与六节派单合同见 `docs/draw-agent-workflow.md`（仓库内文档）。
  配套 5 个通用占位模板在 `docs/draw-agent-templates/`（`design-intent.template.json`、`symbol-pin-evidence.template.json`、`drawing-plan.template.md`、`visual-selfcheck.template.md`、`drawing-submission.template.json`），只含字段结构不含题型答案；流程 `design-intent.json` 不是 `draw compile --intent` 的生产输入。
  从零落图按实测边界选路（单活页可用受控 `preflight → compile → plan → apply` 草稿再 `agent-adjusted` 精修；`agent-adjusted`/`move` 不能从白纸起图；纯离线从零建 `.eprj3` 容器与 `.esch2` 构件有第一公里断点），细则见 `docs/draw-agent-workflow.md` §5 与 §5.8。
  该手册只补充作业步骤与模板，不改变本 SKILL 的分岛/成对/旗标/三关裁决；责任绘图子代理只读使用，SOP/SKILL 更新由 Integrator 单写。
```

### 建议插入位置 B（若 Integrator 只想放在 §8）
- `## 8. 命令面与交付口径` 末尾（GOV1 新加「责任分工」条之后），追加净版第 1–2 行即可（控制在 2 行），§5 路径细节已在统一入口节覆盖。

## 2. `AGENTS.md`（2–4 行指引原文）

### 建议插入位置
- `AGENTS.md` §0 第 2 条「原理图绘制主链是 `agent-adjusted`（及现行离线工程生成手册），不是自动编译器」子条目末尾（GOV1 的「一张图一个责任子代理」条目之后），或「业务线派单（540B8）」绘制线条目列表中。推荐放「业务线派单」绘制线列表（避免 §0 继续膨胀）——两处任选其一，下面给两处原文。

### 建议原文（放在「业务线派单」绘制线条目下，4 行，推荐）

```markdown
- **一图一子代理绘图作业手册**：派给单图唯一责任绘图子代理的任务书可引用 `docs/draw-agent-workflow.md`（通用 01 冻结→02-A 画法→02-B 选路落图→四层自审→看图返工闭环与反背题/两轮硬止损），
  并从 `docs/draw-agent-templates/` 复制 `design-intent` / `symbol-pin-evidence` / `drawing-plan` / `visual-selfcheck` / `drawing-submission` 五个模板实例化。
  派单仍须写全六节并逐字点名真机目标（未授权真机时子代理只交离线候选并标未验收）；A 侧子代理严禁读取 `easyedatool`、B 侧产物及历史参考校准答案目录（黑名单见手册 §1.3）。
  模板中的流程 `design-intent.json` 只作交接记录，不直接作 `draw compile --intent` 输入。
```

### 建议原文（若放 §0 第 2 条末尾，精简 2 行）

```markdown
   - **单图责任子代理作业手册与模板**：单图唯一责任绘图子代理的通用作业闭环、实测选路决策与交卷合同见 `docs/draw-agent-workflow.md`；派单模板从 `docs/draw-agent-templates/` 实例化（禁背题型坐标/答案，流程 `design-intent.json` 非 `--intent` 生产输入）。
     A 侧绘图子代理严禁读取或调用 `easyedatool`、B 侧目录及历史参考校准答案（黑名单见该手册 §1.3）。
```

## 3. 其它共享文件的链接位置与建议原文（任务书 §③ 要求列出）

### 3.1 `docs/handoff.md`
- **建议位置**：「绘制线」行「权威件 / 派单」列末尾追加 `docs/draw-agent-workflow.md`（相对链接 `draw-agent-workflow.md`）；或「绘制路线当前口径」段末追加一句。
- **建议原文（加在「绘制路线当前口径」段末）**：
  `单图唯一责任绘图子代理的通用作业 SOP 与 5 个模板草案见 docs/draw-agent-workflow.md 与 docs/draw-agent-templates/（G04 产出；含 G02/G03 实测选路边界与禁读黑名单）。`

### 3.2 `tasks/TASKMAP.md`
- **建议位置**：由 Integrator 按 `TASKMAP` 现行编号规则为 G04（若挂靠任务编号）加**一行索引**，不在其它段落复制长描述（守「批号状态只写 TASKMAP 一行索引」）。
- **建议一行原文**：
  `| <分配编号> | G04 通用一图一子代理绘制 SOP 与模板（docs/draw-agent-workflow.md + docs/draw-agent-templates/） | 待集成（分支 task/draw-gen-s1-g04，closeout 读数见 G04 REPORT） | docs/verification/draw-gen-s1/G04/REPORT.md（行内代码引用） |`

### 3.3 `tasks/draw-line.md`
- **建议位置**：「当前待派队列」G04 表格行的「产物与完成判据」列，或「派单必写清单」末尾追加一条。
- **建议原文（加在「派单必写清单」末尾）**：
  `派单给单图责任绘图子代理时，任务书附 docs/draw-agent-workflow.md 路径与 docs/draw-agent-templates/ 模板清单，并要求填写首稿封存 SHA、逐脚负控与未验收项声明；G02/G03 已证伪的工具表述以 docs/draw-agent-workflow.md §5 实测选路表为准。`

### 3.4 `docs/draw-agent-assets.md`
- **建议位置**：§3「数据与执行合同」表格后新增一小行说明（定位为流程交接模板，**不是**新的生产数据模型/引擎）：
- **建议原文**：
  `| 流程交接模板（非引擎 schema） | docs/draw-agent-templates/ 下 design-intent / symbol-pin-evidence / drawing-submission 三个 JSON 与两个 MD 模板，配套 docs/draw-agent-workflow.md | 供一图一子代理交接与审查留痕；design-intent 模板不是 draw compile --intent 输入，生产电气/表达仍分别用 CircuitSpec / PresentationSpec |`

### 3.5 `docs/draw.md`
- **建议位置 A**：`## Preflight: the compiler chain front door` 段末或 `## Project-file generation route` 开头，加一句交叉引用：
  `责任子代理从零单活页落图的实测选路与撞墙退出见 docs/draw-agent-workflow.md §5（含下方官方 CLI 建工程口径的实测更正）。`
- **建议位置 B（更正 `docs/draw.md:67` 官方 CLI 建工程失真，G02 `d1_official_open` / G03 GAP-08 实测依据）**：
  - 原文第 67 行写 `New, whole multi-sheet schematic project from scratch → default to creating a standalone .eprj3 project with the official lceda-pro CLI...`。
  - **建议改为（由 Integrator 核定措辞）**：新建独立 `.eprj3` 工程容器当前不能靠官方 CLI 子命令从零创建（官方 4.1.123 命令树无 `project create`，`open` 对不存在路径抛 `database not exists`）；合法空白容器须由已授权在线 session 内 `eda.dmt_Project.createProject`（`fileFormat='EPRJ3'`，仅半离线/全离线模式生效）+ `createSchematic`/`createSchematicPage` 建立（或按任务授权用 `sch.doc.new` 建页），建立后再按本小节做离线页组织/后处理与三关验证；**在离线构件受守卫写回器补齐前，禁止手写 `<meta>||<body>|` 记录流自搓 `.esch2` 页实例**。

## 4. 建议 Integrator 同步核对的其它实测滞后点（均有 G02/G03 证据）

1. `docs/draw.md:73` 与总纲 `:221` 的 `lceda-pro format validate` 调用说明：建议补充 `format validate --file <abs> --json` 的 `--json` 参数、父进程须先清 `ELECTRON_RUN_AS_NODE`/`LCEDA_RUN_AS_NODE`、Medium 完整性、PowerShell `Start-Process` 文件重定向（防 `Popen` 管道只回 CRLF），以及严格 `0E/0W` 受 `CANVAS`（缺则 `COMPANION_MISSING` warning）影响、单文件 `REF_UNVERIFIABLE` info 单列；同时注明**运行官方 exe 前须确认不影响正在使用的立创 GUI 进程**（G02 §0.1 事故教训）。
2. `docs/draw-agent-assets.md:187` 与 `docs/draw-development-process.md:94` 对 `LcedaApplier` 的「只接受空 baseline」表述：按 G03 §4.1-3 源码核实（`lcedaapply.py:2095-2111` 空 baseline 跳过 census、声明 baseline 无 digest 抛 `UNVERIFIED_BASELINE`、`:2113-2141` 非空 baseline 投影比对；`WRITE_ACTIONS` 6 项含 `sch.doc.new`）更正为代码事实，避免把文档滞后误判为 ⑦ 实现 bug。
3. `boardwise-draw` SKILL §5B「每条绘图交付必须打印 P44 四条的数」括号内仍写旧口径「离宿主脚距离、旗域同形、无绕行、岛的两维跨度」，与现行 `docs/draw.md:359-383` 和总纲 §4.4 的「P44 功能关系四项（P1 宿主脚组与支路关系、P2 本地旗簇归属、P3 绕行/可见连接、P4 功能子组对齐；距离与跨度只作诊断不设新阈值）」不一致。建议 Integrator 把括号内文字同步为现行功能关系 P1–P4 表述（保留「每条绘图交付必须打印 P44 四条的数」这句被测试钉住的原文，先查 `tests/test_doc_claims.py` 与 `tests/test_agent_governance.py` 对该行的断言再改）。
