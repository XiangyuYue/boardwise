# 通用「一图一子代理」原理图绘制 SOP（draw-agent-workflow）

> **文档定位**：这是给 **A 侧责任绘图子代理**（以及给主代理派单/验收用）的通用作业方法与工具使用规程。它回答「一个独立上下文的责任绘图子代理拿到陌生题面后，怎样从需求理解一路画到落图、看图自纠错、重载三关并交提交」。
> **它不是**：电路模板库、题型解法库、位号/网名答案表、固定坐标表，也不是新的编译器/布局器/布线器算法说明。文中不出现任何特定题的可背答案拓扑。
> **配套模板**（与本手册同仓，均为流程交接记录模板，不是 `draw` 生产输入 schema 的直接替代）：
> - `docs/draw-agent-templates/design-intent.template.json` — 阶段 01 冻结意图（对齐总纲 §4.2）
> - `docs/draw-agent-templates/symbol-pin-evidence.template.json` — 器件选型、封装、脚号与极性证据
> - `docs/draw-agent-templates/drawing-plan.template.md` — 阶段 02-A 画法组织计划
> - `docs/draw-agent-templates/visual-selfcheck.template.md` — 原生 PNG 逐岛看图自审与返工记录
> - `docs/draw-agent-templates/drawing-submission.template.json` — 责任子代理交卷清单与首稿封存合同
> **证据基线声明**：本手册中的工具能力与路径判断以 G02 工具盘点（`tool_matrix.json`）与 G03 独立复核/差距分析（`gap_matrix.json`、源码复核）以及本批现场离线 `--help` 实测（31+ 子命令全部 exit 0，回执存 `docs/verification/draw-gen-s1/G04/cli_help_receipts.json`）为准。`docs/draw-agent-assets.md`、`docs/draw.md` 或旧总纲段落与上述实测冲突处，本文按实测更正写明，并把需要 Integrator 修订手册原文的建议列入 G04 `REPORT.md`（本手册不直接改那些共享文件）。

---

## 0. 权威顺序与开工必读（防失忆硬闸）

每次开工、每次上下文压缩或同责续接之后，第一个动作是**重新打开磁盘上的现行原文**，不得靠记忆或上一轮摘要背规则：

1. `AGENTS.md`（尤其 §0 五条路线铁律、红线、测试成本与全量闸、开发运行边界）。
2. 通用 SOP `.agents/skills/boardwise/SKILL.md`（与 `.kimi-code/skills/boardwise/SKILL.md` 逐字节相同；R1–R3、bridge 动作与坑表索引、git/删除红线）。
3. 绘制专项裁决 `.agents/skills/boardwise-draw/SKILL.md`（与 `.kimi-code/skills/boardwise-draw/SKILL.md` 逐字节相同；§0-pre/§0/§0A/§1–§7 与 §8）。
4. 长期路线总纲 `docs/draw-development-process.md`（§2 路线与死刑线、§3.1–§3.6 方法与双绘边界、§4.1–§4.5 交接/§4.2 冻结/§4.4 三关）。
5. 资产盘点 `docs/draw-agent-assets.md`（§1–§6，注意本文 §5 对其滞后表述的实测更正）、命令手册 `docs/draw.md` 对应小节、样式规格 `docs/schematic-style-spec.md`（S-01…S-22 与 P7 拒收清单）。
6. 本手册 `docs/draw-agent-workflow.md` 与任务书点名的 5 个模板。

- 若当前 DSH 会话工具清单中存在 `boardwise_draw_workflow`，先调用它，按其返回的 `requiredReading` 逐项实际打开阅读；宿主提供 `tools.guard` 时未调入口会拦截五个目标绘制工具，未注册该工具或无 `tools.guard` 时按上面顺序直接进入，不把缺工具当报错，也不把调过入口当已读懂。
- DSH 当前原生绘制工具只提供离线 compile/plan/lint 和只读证据，未接 `agent-adjusted` 工作单工具与原理图 apply（SKILL 统一入口节原文）。因此真实落图与局部修改命令须通过受守卫 `boardwise` CLI 在任务书授权与锁内执行；会话缺写工具或未获授权时按实际交「受阻」或「待验证/未验收」，绝不绕过。
- **离线 `--help` / 只读离线探针纪律**：凡只核对参数或跑纯离线子命令，给子进程环境设 `BOARDWISE_NO_AUTO_DAEMON=1`，防止误连或自动拉起 bridge daemon。授权真机步骤则在 `bridge-real` 锁内运行，按现场回执处理 daemon 连接，不擅自杀共享 daemon 或拉起重复实例。

---

## 1. 身份与边界：你是这一张图的唯一责任绘图子代理

### 1.1 一图一子代理（最高优先级绘制裁决，岳 2026-12-26 裁）

- **粒度**：一张图＝一份完整交付原理图／整份工程图纸（多页工程也按整份算一张，严禁按页或按功能岛拆给多人）。
- **你的全责**：从阶段 01 需求提取与电气意图冻结、器件库/封装/脚号/极性核实、`SymbolProfile` 校准核对，到阶段 02-A 画法组织、02-B 放置/连线/旗标/标签/文字落图、看原生图自纠错，直到交出 `drawing-submission.json` 与封存证据，**全部由你这一个责任绘图子代理从头负责到底**。
- **A/B 各自独立**：A 侧一张图由一个 boardwise 绘图子代理负责；同题 B 侧一张图由另一个完全独立的参考流程绘图子代理负责。两人上下文、目录、工程互不相通，严禁 A/B 互代。

### 1.2 四方角色边界（一张表记牢）

| 角色 | 做什么 | 严禁做什么 |
| --- | --- | --- |
| **你（A 侧唯一责任绘图子代理）** | 做本图 01/02 全部工作与看图自纠错；按 03/C/D 与主代理的独立审查意见在**本图同一会话（或同责修订会话）**另存轮次 `r01`、`r02`… 修订；交 `submitted` 提交 | 找其他子代理画子模块拼岛；请求主代理代画/代改坐标/代写规格；自己签 `accepted`；拿 B 侧输出当底稿 |
| **主代理（或 swarm lead）** | 目标拆解、派单、题面与信息隔离、资源与真机串行调度、审 diff 与证据、独立验收与集成 | 亲自画整图、替责任子代理改图冒充自主、按功能岛拆多个并行绘图者拼一张图 |
| **03 独立审查子代理** | 全新上下文，只拿中立输入从零复算并试图推翻结论（含错网变异负控），写 `acceptance.json`/`ACCEPTANCE.md` 判读 | 改画布、替责任子代理画图、先读实现者推理再下结论 |
| **C（电气与需求）/ D（视觉）独审** | 全新上下文、**只审不画、不改画布**；C 核需求覆盖/等价/脚功能/NC/隔离，D 只看原生 PNG 盲写逐岛判读；C、D 各自先封存结论再互看/对账 | 拿离线 lint 代替看图、拿 B 网表当开放题唯一标准、替责任子代理修图 |

- **审查意见怎么回来**：03/C/D 或主代理验收不通过时，拒因退回**你（本图唯一责任子代理）**修订。修订另存新轮次 `rNN` 与新目录，首稿 `r00` 以及过程中的失败/拒答/超时件**先原样快照 + SHA-256 清单封存，永不覆盖**。
- **六种阶段状态**（总纲 §4.1）：`submitted`（你已完成提交待核）、`accepted`（只由独立验收者写，且只授权进入下一步，02 accepted 也只代表可送 03）、`blocked`（身份/结构/工具前置未放行或受阻）、`rejected`（明确失败/变异逃逸/申报与实测不符）、`needs_user_decision`（缺岳/设计者拍板的关键选择）、`needs_more_evidence`（必查项缺失、有未解释 `skipped`/`unknown`/未启用项）。
- **退回从哪里重跑**：源或意图变 → 从 01 重来（重新冻结与登记 SHA）；图面产物变 → 从 02 重来（重验 02 与 03）；纯审查证据不足 → 03/C/D 补证（`needs_more_evidence`）。严禁在原记录上把红状态直接涂成绿。

### 1.3 信息隔离与禁读黑名单（防污染，任务书黑名单 + 运行后审计）

你是 A 侧责任绘图子代理，**严禁读取、运行或引用 B 侧参考工具与任何历史参考答案来画你的图**。下列路径一律写行内代码、不点不开（主代理也不得把它们当提示词喂给你）：

- 参考项目与外部工具（**仅限被正式盲测任务书点名隔离时生效**）：盲测期间禁读参考工程输出与现成 TOML 答案防背题；**非盲测的路线研发允许只读学习 `D:/dsh/pcbclitool-re` 的文档、格式契约与生成机制**（现行绘制路线见 `AGENTS.md` §0.2：对标 EasyEdaTool 发展，本文基于 `agent-adjusted` 的整图初稿流程已冻结作历史参考，局部修图与三关验收纪律仍适用）。
- 历史校准与参考拆解细节：`.tmp_ref_calib/**`、`docs/verification/ref-calib-1226/**`（丙校准报告/metrics 答案）、`docs/verification/draw-gen-s1/G01/**`（含 B 侧手册与参考例子）。
- 含参考具体接法的分析原稿：`docs/verification/draw-gen-s1/G03/**`（`gap_matrix.json`/`REPORT.md` 中涉及参考 TOML 具体接法的段落）。本手册已经把其中通用的流程、契约与工具边界提炼干净，你**只拿本手册和任务书点名的通用规则**，不需要也不允许去读 G03 原文找参考接法。
- 历史参考答案工程：`evidence/**/reference/**`、`evidence/068d1c/**` 等参考底稿目录、岳封存的参考原工程（题面未提供时）、B 侧 `<B_ROOT>` 目录与 B 侧 `design-intent`/TOML/编译输出。
- **跨题污染**：换一道新题时，主代理应给你全新上下文（只给新共同题面与本通用 SOP），不把上一题的具体拓扑/选型表带给你；只有「同一道题的同一责任子代理返工修订」才延续你自己的上一轮上下文。若你的会话历史中意外含有上述参考细节，主动向主代理声明并要求换全新会话，不带着污染画首稿。

你可以读的：共同题面（自然语言或题面给定的图纸/工程）与任务书点名的公开离线器件池/本地库缓存；本 §0 列出的现行 SOP、样式规格、命令手册与本通用作业手册；你自己冻结的 `design-intent.json`、`symbol-pin-evidence.json`、规格、轮次产物与拒因回执；官方数据手册或本地已有资料（默认离线，禁联网）。为核对工具契约，你也可以只读 `src/boardwise/` 中相关模块的 docstring/schema（如 `circuitspec.py`、`presentationspec.py`、`symbolprofile.py`、`eprj3gen.py` 的公开合同），但**禁止**为了改工具而改 `src/`。

---

## 2. 开工前硬检查（Step 0：没核对完不写第一根线）

### 2.1 真机/bridge 授权三把锁与 R1–R3（缺一把就不碰活页）

本手册凡写到 `draw preflight`（live 只读也会连 daemon 读现场）、`draw plan`（live 页）、`draw apply`、`edit apply`、`bridge call` 写动作、保存/关闭重载、原生导出等涉及宿主/bridge 的步骤，**前置条件必须全部满足**：

1. **任务书逐字点名目标工程与页策略**：默认只允许写 V4 测试工程 `test v4`（`doc.list` 显示 `/test v4` 或 `test v4` 时按白名单规范化比较，但 R1 核对以任务书逐字目标为准）；岳/任务书另行批准的独立隔离测试工程（推荐每张图一套独立工程，见 §2.3）也可，但必须在任务书里写出**精确工程名**与存放根目录。`test` / `test2` 是老版本 V3 工程，不是默认目标（须显式 `BOARDWISE_WRITE_PROJECTS` 放行且任务点名）。
2. **任务清单权限与全局串行锁**：Swarm 任务 manifest `.boardwise-task.json` 必须 `allow_bridge=true`；所有真机/bridge 写与宿主导出操作放在 `swarm_task.py lock-run --name bridge-real` 全局互斥锁内串行执行（`test_agent_governance.py` 已把 `bridge-real` 锁强制绑定 `allow_bridge=true`，无权限任务会被机器拒）。`lock-run` 的子命令放在 `--` 之后（`tools/swarm_task.py` `cmd_lock_run` 源码显式剥离首个 `--` 并在缺少命令时报 `lock-run 需要在 -- 后给出要执行的命令`），示例形式（须已满足 `allow_bridge=true`）：`python tools/swarm_task.py lock-run --name bridge-real --repo <任务worktree> --timeout-seconds 120 --command-timeout-seconds 180 -- <要执行的boardwise命令及参数>`。同一时刻只激活/操作一个目标测试工程窗口，**绘图子代理之间绝不并发抢宿主**。
3. **daemon 写白名单**：bridge daemon 只在启动时读取一次 `BOARDWISE_WRITE_PROJECTS`（默认仅含 `test v4`）。若目标是你新获批的独立工程名，须由主代理在启动 daemon 前把精确名称写入该白名单；子代理不擅自重启正在服务岳或其它窗口的 daemon。
4. **R1–R3 逐条执行**：
   - **R1 身份判定**：动手前先 `doc.list`（只读）核焦点工程名与任务书**逐字一致**，并用 `sys.identity` / `document.current` 核对窗口与文档焦点（两层焦点可能不一致，坑 1/50），再核 `projectUuid` 与目标 `pageUuid` 及页特征。内容长得像参考电路**不能**当身份证明。每次写动作都显式携带 `pageUuid`（或 `draw plan/apply` 的 `--page <uuid>`），并多窗口在线时带 `--project` 或 `--instance` 指定窗口。
   - **R2 事故申报**：怀疑「删错/损坏」前，先用 R1 同一套证据（工程名 + uuid + 磁盘结构）重建现场；证据不足只报「异常待裁」，不假报警。
   - **R3 找不到 ≠ 已清**：目标工程/页找不到就停下来问主代理，不自行解释、不自行换成 `test`/`test2` 或别的工程。
   - **禁地**：`毕设FOC驱动板`、`CH340G.eprj2`、`ROBOT ctrl FOC.eprj2` 以及岳的一切真实工程，任何情况下不写、不删、不改。
   - **不干扰岳的窗口**：严禁对岳正在使用的立创窗口抢焦点、切页、关工程或处理恢复弹窗；严禁 `taskkill` 或重启岳的立创进程。

**若任务书写「禁止 bridge/真机」或未满足上述条件**：你只做离线 01 意图冻结与离线草稿候选（如离线 `draw compile` 几何试算），交卷明确写「未真机落图 / 未做持久化三关 / 未验收」（状态用 `submitted` 附未验收声明或 `blocked`/`needs_more_evidence`），绝不自行连 daemon 或跑 `lceda-pro.exe`。

### 2.2 立创进程基线与官方 `lceda-pro.exe` 安全红线（血的教训）

- 官方 `lceda-pro.exe` 只在 **Medium 完整性进程**（`whoami /groups` 可见 `S-1-16-8192`）下从**安装路径**（如 `D:\lceda-pro\lceda-pro.exe`）运行，绝不用仓库树内 Low 标签 exe 副本（Low 完整性 shell 跑官方 CLI 会失败）。
- **环境净化**：任何调用 `lceda-pro.exe` 或 `boardwise lceda` 的父 shell / Python 进程，**先移除 `ELECTRON_RUN_AS_NODE` 与 `LCEDA_RUN_AS_NODE`**（DSH 父进程常带 `ELECTRON_RUN_AS_NODE=1`，不除会让 Electron 落入纯 Node 模式挂起；`boardwise lceda` 源码继承父 env 不做过滤）。PowerShell 写法：
  ```powershell
  Remove-Item Env:ELECTRON_RUN_AS_NODE -ErrorAction SilentlyContinue
  Remove-Item Env:LCEDA_RUN_AS_NODE -ErrorAction SilentlyContinue
  ```
- **进程冲突事故纪律**：G02 批次在官方 CLI 探针窗口内发生了岳原有 5 个立创 GUI 进程同时退出的事故（见 G02 §0.1；本批 G03 与 G04 因此**全程未运行 `lceda-pro.exe`**）。因此：
  1. 本阶段（及任何未获专项真机授权的任务）**严禁**自行启动 `lceda-pro.exe`（含 `--help`、`open`、`invoke`、`format validate`）或拉起 GUI。
  2. 获准真机步骤前，先在 `bridge-real` 锁内做只读进程基线：`Get-Process lceda-pro -ErrorAction SilentlyContinue | Select-Object Id, StartTime, Path`，把 PID 与启动时间写入证据；运行前后对照，若出现异常退出或恢复弹窗立即停手并上报主代理，绝不自行重开或杀进程。
  3. `format validate` 虽属本地离线校验（不需 session），但因上述进程共存风险与本机管道传输受阻记录，只在主代理在锁内明确放行后按 §6.2 的干净环境 + 文件重定向方式运行一次，失败不重试死循环。

### 2.3 目标工程与页面隔离选择（防跨页同名网并联与位号互踩）

- 立创的 `Protel2` / `sch.netlist` 是**工程级**网表：同一工程不同页上的同名网络（例如都叫 `GND` 或同一电源名）在宿主电气模型里会并成同一个网络，位号池也是全工程共享的（保存时可能为全工程唯一性给器件重新编号）。
- **优先方案（选项 I）**：每张受测图用**独立的新建 `.eprj3` 隔离测试工程**（一个工程一张图，独立 `projectUuid`、位号池、网络命名空间），工程名由任务书精确点名。
- **备选方案（选项 II，仅在岳/主代理点名时复用 `test v4`）**：必须全程 `bridge-real` 串行；确认 `test v4` 原页已有位号池和同名网；任何时刻只放一张受测图并逐页隔离验收；清理自建页只能用 `doc.delete_page`（`risk=create` 需 `confirm:true`）且经任务书明确授权，**绝不删 `test v4` 原有任何页**；逐脚核对严格按本页 `UniqueId` 过滤。

### 2.4 预算、进程与机器纪律

- 预算（步数、墙钟、token/工具调用）以任务书第⑥节为硬上限；接近上限即交回已完成内容、实测读数与剩余问题，不扩项续命。
- 探针/脚本单进程运行，禁止 `multiprocessing`/线程池 fan-out；前台命令显式设 `timeout`。
- 测试只走 `E:/boardwise/.venv/Scripts/python.exe tools/swarm_task.py run-tests` 跑 `allow_levels` 内级别（默认 L0/L1），独立 `--basetemp` 由入口管理；禁 `-n auto`、禁 `--dist load`、未经岳逐次批准禁跑全量。
- 删除一律进 Windows 回收站（按 `AGENTS.md`/`SKILL.md` 的 `Microsoft.VisualBasic` `SendToRecycleBin` 写法），严禁 `rm`/`rm -rf`/`unlink`；不碰 `git checkout --`/`git restore`/`reset --hard`/`clean`/`stash`；工程容器（`.epro2/.eprj2/.eprj3/.epru/.esch/.esch2/.epcb` 及 `.bak` 等派生副本）**一律不 commit**（R4）。

---

## 3. 阶段 01：理解与设计（不急着落图）

> 目标：把「自然语言或原理图图片/PDF/工程」变成**自己真正理解、证据齐全、逐脚三态明确**的冻结意图。开放题允许合理等价设计，不要求也不允许强迫用户先备网表；但你不能把设计责任推给编译器去猜。

### 3.1 两类题面与七类需求拆解

- **自然语言开放题**：题面给功能、供电/性能、接口与约束，不给现成网表。你自行提取电气关系、补全合理电路拓扑、查资料定器件与脚网，冻结期望电气表作为 Gate 1/Gate 2 的 `expected`。
- **原理图 / 指定复现题**：题面给原理图（图/PDF）或既有工程。你从图纸/工程提取器件、脚网、结构与 NC，查 datasheet 消歧后对源复现；`expected` 取源工程/源网表（或题面指定的复现基准）。

把需求按七个通用维度拆成条目写入 `design-intent.json` 的 `requirements[]`（每条给 `id`、`category`、`text`（显式要求原文要点）、`mappedModules`、`relatedNets`、`acceptanceCheck`、`sourceEvidence`）：
1. **供电**：输入电压范围、极性、纹波/瞬态、输入源类型；2. **电源轨**：内部需要哪些电源电压/功率轨；3. **主链**：主信号或主功率从哪进、经过什么变换、从哪出；4. **接口**：连接器/通信/采样/控制接口的电气电平与协议；5. **保护**：过流/过压/反接/浪涌/钳位/滤波等题面要求；6. **隔离**：隔离边界位置、隔离耐压/爬电或两侧禁共地要求；7. **机械/图幅**：连接器脚位顺序方向、板框/尺寸或页数图纸约束（若题面给了）。

### 3.2 三栏分流：显式要求 vs `assumptions` vs `needs_user_decision`

| 栏位 | 放什么 | 处理规则 |
| --- | --- | --- |
| **显式要求 `requirements[]`** | 题面明写的功能、电压/电流范围、接口、隔离与机械约束 | 逐条映射到功能模块与网络，写清怎样算「满足」；不得漏项后靠后期解释 |
| **推断假设 `assumptions[]`** | **非关键、常规**的工程细节（例如常规档位范围内选去耦电容容量档位、常规通用上拉量级等） | 按工程惯例自己定，但必须写进 `assumptions[]`：陈述、工程依据、对电气/封装的影响，并在 `decisions/ledger.md` 以 `ASSUMPTION` 栏披露；不得把改变拓扑或安全等级的选择伪装成假设 |
| **关键不明 `needs_user_decision`** | ① 供电电压/功率等级不明；② 隔离耐压与安规边界不清；③ 关键接口协议或极性冲突；④ 题面自相矛盾；⑤ 指定复现中源网表存在脚功能冲突等源设计疑点 | 立即把 `needs_user_decision.triggered` 置 `true`，阶段状态写 `needs_user_decision`，**暂停落图**交回主代理问岳/设计者。列 **3–5 个以内**最关键问题（硬上限 5 个，不足不凑数），每个问题给 2–3 个可选方案、代价/依据与你的建议（建议不代替拍板） |

**严禁编造**关键参数，也严禁把所有小事都推给用户问：判断标准是「这个选择会不会改变电路正确性、安全性、隔离边界或接口协议」。不会 → 自定常规值并披露进 `assumptions`；会 → 停下问。

### 3.3 选型与资料核实（`symbol-pin-evidence.json`）

- **来源优先级与零联网默认**：本地官方库缓存 / 本地已有 `.elibz` 或库索引 / 任务书附带的离线器件池与 datasheet → 官方数据手册（datasheet 页码、表号、封装脚位图）→ MPN 与 LCSC（C 号）绑定。默认**禁联网、禁 `lib pull`、禁网页抓取**；任务书明确授权联网拉库时，在 `symbol-pin-evidence.json` 记录授权原文与拉取文件哈希。
- **封装与脚位变体**：核对所选 MPN 的**具体封装**与符号脚号是否一一对应（同系列不同封装脚号常不同），同时核对焊盘/land pattern 尺寸是否匹配；记录 `deviceUuid`、`libraryUuid`、`symbolRef`、`package`/`footprint`（拿不到官方库在线查询时，只记录本地缓存实有字段，缺失字段如实写 `null` 并在落图前确认解析路径）。
- **逐类极性/脚序核对清单**（逐项写进 `symbol-pin-evidence.json` 的 `categoryChecks` 与逐脚 `pins[]`）：

| 器件类别 | 必须核实的极性/脚序事实（查 datasheet + 符号 `PIN` 记录双对） |
| --- | --- |
| 二极管 / 稳压管 / LED / 桥堆 | 阳极 A 与阴极 K 分别对应哪个**脚号**；不同库符号脚 1 可能是 A 也可能是 K，绝不背「1=K」；LED 极性；桥堆交流输入两脚与直流正负输出脚 |
| 光耦 | 输入侧（LED）脚号与极性、输出侧（晶体管/达林顿等）脚号与 C/E 或集电极方向；输入侧和输出侧各属哪个隔离域，严禁跨侧共地 |
| MOS / 功率开关 | G / D / S 脚号、N 沟道或 P 沟道、体二极管方向（源到漏还是漏到源）、散热/裸焊盘是否接 D 或 S |
| 变压器 / 耦合电感 | 各绕组（原边/副边/辅助绕组）脚号归属、同名端（点标）位置与极性方向、多绕组与 `CircuitSpec.windings` 关系、隔离域分界 |
| 运放 / 比较器 / 模拟 IC | 正电源脚、负电源或地脚、输出、同相/反相输入，以及失调调零、补偿、使能、裸焊盘 EP 等附加脚处理依据 |
| 连接器 / 排针 | 1 脚定义与脚序递增方向、插头/插座镜像视角、屏蔽壳/固定脚电气处理、接口线序与防呆 |
| 多单元 IC（如多运放/多门） | 单元号 `unit` 与每个单元脚号映射；公共电源/地脚挂在哪个单元或公共单元上（看库符号实际单元划分） |

- **库元数据 `U?` / `designator` / `ic` 不可信，核心人工指定**：库符号的前缀（`U?`、`T?`、`R?`）只是符号命名习惯，历史上出现过功率管类符号被标成 `U?`、磁性件漏标核心前缀、二端件被误标 `ic` 的情况。因此：
  1. **核心（`core`）由你按电路功能与主功率/主信号链显式指定**（承担主要能量变换、控制或信号处理角色的器件），写进 `design-intent.json` 的 `topology.modules[].core` 和 `PresentationSpec` 的 `modules[].core` / `islands[].kind="core"`；
  2. 在 `symbol-pin-evidence.json` 里同时记录 `libraryDesignatorPrefixObserved` 与 `isCoreByFunction`、`coreDecisionReason`，证明你的核心判断来自电路功能而非首字母；
  3. `CircuitSpec.parts[].id` 与最终位号的分配考虑宿主全工程位号池（见 §6.4 保存重编号映射），不拿 `core` 身份去绑死某个固定测试位号。

### 3.4 `SymbolProfile` 两阶段：离线初值可以试算，真机校准才能落图

`draw compile` / `draw plan` / `draw apply` 的 `--profiles` 消费 `{"profiles": [SymbolProfile, ...]}`（`draw compile --help` 已核实）。`boardwise-draw` SKILL §8 明文：`--profiles` 必须先在真机上量过，不许拿没量过的 profile 落图。

- **Stage A — 离线初值（只准离线试算草稿，标 `offline-unverified-text`）**：
  - 来源：对本地解析得到的 `SymbolDetail` 用公开纯函数 `boardwise.core.symbolprofile.from_parsed_symbol`（`src/boardwise/core/symbolprofile.py:886`）或 `unit_profiles_from_parsed_symbol`（`:1094`），或本地 `.elibz` 解析产物的方法 `symbol_profile()`（`src/boardwise/parsers/elibz.py:141`）；也可对已有 `.eprj3` 跑 `boardwise draw v4-facts --file <eprj3> --profiles <已有profiles.json> --out-profiles <out.json>` 补实例 `rotation`/`mirror` 证据（注意它**不重测文字几何**）。
  - G03 实测确认：上述离线构造函数能给出脚尖 `tip`、`direction`（来源标 `pin-record`）与 `length`，但**`texts` 为空**（parser 不暴露 ATTR 文字几何，`symbolprofile.py:305-312`），且 **rot90/270 宿主会重锚文字行**（`:318-322`）。因此 Stage A profile 只能做离线候选试算，必须标 `calibrationStatus="offline-unverified-text"`、`allowedForLiveLanding=false`。
- **Stage B — 真机校准（落活页前硬前提，`host-measured`）**：
  - 在已授权活页（`bridge-real` 锁内、先契约实测）用 `sch.component_pins`（或宿主 `getAllPins`）量取使用姿态下各脚脚尖坐标与方向，用 `sch.geometry`（`bboxIds`）与原生 SVG 文字框量取 `Designator`/`Value` 文字锚与符号本体边界；
  - **按实际使用的每个姿态分别实测**（如 rot `0` 与 rot `90`，以及若用 `mirror` 则分别量对应 `mirror=true` 姿态），**禁止从一个姿态外推全部姿态**。90/270 旋转与 `mirror` 复合在参考样本中极稀缺，绝不拿未实测公式直接落真机；
  - 必须同时确认：文字锚已校准（不是 `min_text_gap=0` 的无文字锚状态）且 **native symbol art 是真实原生图形**（变压器有绕组与同名端、光耦有内部图元，不是空心灰框替身）。
  - 测量凭据写入 `design-intent.json` 的 `symbolProfiles[]`：页 uuid、探针/回执 ID、量法、姿态、profile 文件 SHA-256。
- **缺 profile / 未校准时怎么办**：
  1. 离线允许用 Stage A 初值跑 `draw compile` 看候选几何，但报告只能写「离线未校准草稿候选」；
  2. 正式落活页前必须完成 Stage B；若当前任务禁真机或缺校准条件 → 交「离线候选未验收 / `blocked`（缺实测 profile）」，**严禁**拿测试 fixture 里别的符号 profile 改个名字冒充、严禁克隆其它电源旗 profile 改名冒充已实测旗 profile 落真机；
  3. 电源旗 profile 特别注意：若电路网 `class` 已正确设为 `power` 却仍缺旗，先查 `--profiles` 是否缺对应 `PWR-<网名>` 旗标 profile（SKILL §0A.4 实测边界）。可复用已入库且同源已实测的 `PWR-*` profile 资产（须核对符号来源一致），或用已实测的 `sch.place_power` 通道放置；未实测替身禁落真机。

### 3.5 脚状态三分表与电源/地/隔离显式名单

- **逐脚三态（外加已知切片外脚单列）**：每个业务器件的每一个脚都必须且只能归入下列一类：
  1. `nets`（接网脚）：写明网络名与该网 `cls`（`power` / `gnd` / `signal`）及依据 `provenance`；
  2. `explicit_nc`（**显式 NC**）：datasheet 明确要求 NC 或电气上明确应打 NC 叉的脚，**必须附 datasheet 依据**；落图后对应宿主 `NO_CONNECT` 标记（`audit-page` 的 `explicitNc` 只认带 `NO_CONNECT ATTR` 的脚）；
  3. `unmentioned_pins`（**未提及脚**）：题面/源没有说明的脚，物理上悬空——**不打 NC 叉、不接电源地、不为了刷 ERC exit 0 把它伪装成 NC 或随便接个网**；
  4. `knownSliceOutsidePins`（**已知切片外脚**）：因题面只截局部模块而明确在切片外的脚，单独列清单，不混进显式 NC。
- 为什么必须分这么清：未提及脚若被接到 `GND`/`VCC` 会造成实际电路错误（校准历史上有过未提及 IC 脚被误接 `GND`/`VCC` 的教训）；反过来把显式 NC 混进普通网或反过来乱打叉，都会破坏逐脚验收。
- **电源/地旗名单显式写出，不靠网名猜**：在 `power` 与 `ground` 字段明确列出所有电源旗网与地旗网（自定义电源轨如 `HVDC` 若不在名单里就可能被误当信号打网络标签）。同步给出：
  - `signalLabelAllowlist`（允许打网络标签的跨岛信号白名单）；
  - `forbiddenLabelNets`（禁标签网，默认包含全部 `power` 与 `ground` 网、岛内短网及电路禁标签网）；
  - `isolationDomains[]`：每个隔离域的电源网、地网、严禁共地的对方域网络与隔离带禁穿插说明。

### 3.6 写 `design-intent.json` 并映射总纲 §4.2

`design-intent.template.json` 的顶层字段与总纲 §4.2 的对应关系如下（总纲 §4.2 编号共 8 项：第 1–7 项为 C1 初稿必备七项，第 8 项审查基线注明「C3 任务必填」，故 C3 时填第 8 项，C1 填 `null`）：

| 总纲 §4.2 项 | 模板字段 | 填写要点 |
| --- | --- | --- |
| 1. 身份与来源指纹 | `source`、`identity` | 题面/源文件路径与 SHA-256；开放题 `benchmarkBasis` 写明「以本条冻结期望电气表为对拍基准」；`boardUuid`/`schematicUuid`/`sheetUuid`/`pageUuid`/`projectUuid`；活页以 `doc.list`/`sys.identity`/`preflight` 实读为准（`plan.target.pageUuid` 不作身份） |
| 2. 电气事实与脚状态三分表 | `nets`、`explicit_nc`、`unmentioned_pins`、`knownSliceOutsidePins`、`parts`、`assumptions` | 期望网与成员、每网 `cls`（`power/gnd/signal`）、等价选型依据 `equivalenceBasis`；显式 NC（带 datasheet 依据）、未提及脚、切片外脚严格分列 |
| 3. 符号与 profile 实测凭据 | `symbolProfiles`、`parts[].symbolEvidenceRef` | C 号/`deviceUuid`/`symbolRef`/单元号；profile 量法（`getAllPins`/`sch.component_pins`/`bboxIds`/`from_parsed_symbol`）、测量页 uuid、探针 ID、姿态、SHA-256；未校准替身显式标记且 `allowedForLiveLanding=false` |
| 4. 极性与脚序证据 | `symbol-pin-evidence.json`（由 `symbolEvidenceRef` 引用）与 `pinConflictScan` | 二极管 K/A、光耦两侧、变压器绕组与同名端、连接器等资料页码/表号；01 冻结前扫源网表脚冲突，疑点记 `needs_user_decision` |
| 5. 功能拓扑与读向 | `topology`（`modules`/`core`/`owner`/`mainPaths`/`crossIslandBoundaries`/`islandDecisions`）与 `pairedBranches` | 主链与读向、核心与附件归属（`owner` 与共享网）、拆/合岛三句话（功能理由、空间/信号关系、预期图形结果），跨岛信号标签与合岛铜边界 |
| 6. 电源/地旗与标签显式名单 | `power`、`ground`、`signalLabelAllowlist`、`forbiddenLabelNets`、`flagAndLabelContract` | 不靠名字猜；成对支路一致性约束、信号标签白名单与禁标签网、标题栏禁地与图幅（`styleAndPage`） |
| 7. 隔离域与风格硬约束 | `isolationDomains`、`styleAndPage` | 高低压分区不穿插、隔离地禁共地、文字不隐藏规则、用户锁（注明锁姿态还是锁网格） |
| 8. 审查基线（仅 C3 必填） | `reviewBaseline` | C3 任务填修改前 `Finding`（规则 ID、位号、脚/网、严重度、证据哈希）与宿主 DRC/ERC 基线计数；C1 填 `null` |

#### 关键防混：流程 `design-intent.json` ≠ `CircuitSpec` ≠ `PresentationSpec` ≠ `--intent` 输入

很多子代理在这里踩 ③用法错误，必须分清四个东西：

1. **`design-intent.json`（本手册模板）**：给人和审查者看的冻结记录，**不能直接**传给 `boardwise draw compile --intent` 或 `boardwise draw propose --intent`！那两个命令的 `--intent` 参数读的是代码里的 `DesignIntent` 文法合同（095 A4 / 090 A1，`--help` 已核实），schema 不同。
2. **`circuit.json`（`CircuitSpec`，生产电气事实）**：只放器件、网、NC、开放接口与电气工况，**不塞颜色、坐标、视觉偏好或功能分岛**。经现场实例化 `CircuitSpec(...).to_jsonable()` 实测（`src/boardwise/core/circuitspec.py:315`），真实 JSON 顶层键为 `kind`（值 `boardwise-circuit-spec`）、`specVersion`（值 `1`）、`parts`、`nets`、`nc`、`openInterfaces`、`operatingConditions`、`draft`。其中 `parts[]` 键为 `id`、`symbolRef`、`value`、`mpn`、`lcsc`、`params`、`provenance`；`nets[]` 键为 `id`、`class`（注意 JSON 键是 `class`，Python 属性名才是 `cls`）、`members`（形如 `"<REF>.<脚号>"` 字符串数组）、`provenance`、`scope`；`nc[]` 键为 `pin`、`provenance`。变压器等多绕组结构用 `windings`（字段合同见 `circuitspec.py` 的 `SpecWinding` 定义，用时读源码或 `to_jsonable()` 核实，不手编键名）。
   下面是从生产类 `to_jsonable()` 实跑得到的最小结构骨架（仅示意键名，尖括号占位值需替换）：
   ```json
   {
     "kind": "boardwise-circuit-spec",
     "specVersion": 1,
     "parts": [
       { "id": "<REF>", "symbolRef": "<SYMBOL_REF>", "value": "<VALUE>", "mpn": "<MPN>", "lcsc": "<LCSC>", "params": {}, "provenance": "<datasheet 页码或题面出处>" }
     ],
     "nets": [
       { "id": "<NET_NAME>", "class": "power", "members": ["<REF>.<PIN>"], "provenance": "<依据>", "scope": "" }
     ],
     "nc": [
       { "pin": "<REF>.<NC_PIN>", "provenance": "<datasheet NC 依据>" }
     ],
     "openInterfaces": [],
     "operatingConditions": {},
     "draft": false
   }
   ```
   序列化/解析请调用 `src/boardwise/core/circuitspec.py` 的公开 `CircuitSpec` 与模块加载函数生成/读回校验（先读该文件确认当前公开函数签名），不手写未校验结构硬塞。
3. **`presentation.json`（`PresentationSpec`，生产表达语义）**：放 `modules`/`core`/`owner`/`role`、`islands`（`id`/`parts`/`kind`/`group`/`owner`/`side` 等）、`mainPaths`（含 `attachments`）、`seriesBranches`（仅限两件私有中点链）、`labelPolicy`、`partTexts`、`textPlacement` 等**合同已实现字段**（以 `src/boardwise/core/presentationspec.py` 的 `from_dict`/`to_jsonable` 与 `docs/draw.md` 现行字段表为准）。解释器只消费意图，**没实现的约束不许写进规格假装已有**，更不许往里写坐标/`offset`/`rotation` 锁（除合同明确允许的锁字段外，按 §4 规则）。生成后用 `PresentationSpec.from_dict` 或 `boardwise draw compile` 的参数解析先验证可读，不拿 `design-intent.json` 改个名就喂给 `--presentation`。
4. **`--intent`（可选的文法意图输入）**：只有当 `docs/draw.md` 与 `presentationspec.py` 明确给出 `DesignIntent` 合同样式且你确认需要时才额外编写，与本模板的流程记录分开命名、分开存放。

### 3.7 自我审查设计合理性与 01 冻结

落图前用现有**离线只读**工具帮助发现脚冲突与理解偏差（这些工具只读文件，不写画布）：

- `boardwise draw explain <源 .epro2 或 .eprj3 路径（位置参数 FILE）> --summary`：读共享 `NetlistView` 与语义程序给出全网表清单（exit 0 已答 / 2 参数或查询名被拒 / 3 模型无器件）。
- 单点追问：`boardwise draw explain <FILE> --net <网名>`、`--part <REF>`、`--from <REF1.PIN> --to <REF2.PIN>`（判断 `same-net`/`series`/`parallel`/`none`/`unknown`）；同位号重复实例用 `--source-id` 或 `--from-source-id`/`--to-source-id` 消歧（歧义会被具名拒绝，绝不乱猜）；多板工程用 `--board <BOARD_UUID>`。注意它吃的是 `.epro2` 或 `.eprj3` 位置参数，**不是** `--file` 参数，也不能直接吃 `circuit.json`。
- `boardwise draw v4-facts --file <.eprj3 路径>`：从 V4 `.eprj3` 提取事实（可选 `--board` 指定板；带 `--circuit <c.json> --out-circuit <enriched.json>` 丰富旗证据；`--out-evidence`/`--out-presentation` 产证据与表达 sidecar；`--out-profiles` 须配 `--profiles` 且只补实例姿态证据）。适合已有 `.eprj3` 源工程时提取源事实，不用于凭空造新设计。
- 离线规则审查（查源网表脚冲突、供电/地短路、缺 NC 等规则类问题）：对已有 `.enet` 或 `.epro2` 快照运行 `boardwise review <file> --json <report.json> --view schematic`（`boardwise review --help` 已核实位置参数 `file` 与 `--json`/`--view`）；或 `boardwise checkup --file <.epro2> --out <目录>`（`--help` 明确 `--file` 为纯离线回退，不连编辑器与 daemon）。**不要**在未授权时加 `--live` 或跑不带 `--file` 的 `checkup`（那会去读活工程）。

审查时记住三条：
1. **开放题允许合理等价设计**：在满足题面功能、电气应力、接口与约束前提下，允许等价器件选型、等价电路实现与合理参数取值；每处等价写清 datasheet 参数或脚位依据（`equivalenceBasis`），后续 C 审区分「合理等价」与「漏项/错项」。**绝不拿参考 BOM 或历史四题答案硬套**。
2. **规则绿 ≠ 电路对**：现有离线 review 抓不全 `BOOT0` 类脚功能错接、光耦两侧共地等深层问题；反过来 `erc`/规则警告 exit 非 0 也不能靠把未提及脚接电源地或全打 NC 消掉。所以先按 datasheet 核脚功能，再参考工具报告。
3. **源设计疑点不擅改**：指定复现题发现源网表脚冲突或设计错误（如 `BOOT` 脚功能冲突），登记 `needs_user_decision` 交设计者裁定；开放题自己尚未冻结的草稿发现不合理，在 01 内修正并写明依据。

**冻结动作（必须按顺序做）**：
1. 完成 `design-intent.json` 与 `symbol-pin-evidence.json`，确认 `needs_user_decision.triggered == false`（若为 `true` 立即停止在 01 交回主代理，状态 `needs_user_decision`）。
2. 写出对应 `circuit.json`（`CircuitSpec`）并用生产解析函数校验可读，核对 `circuit.json` 的网成员/NC 与冻结意图一致。
3. 计算 `design-intent.json`、`symbol-pin-evidence.json`、`circuit.json` 的文件 SHA-256，写入 `stages/01-planning/submission.json`（含 `status: "submitted"`、输入清单与哈希、01 自审记录），并在 `decisions/ledger.md` 按 `FACT` / `USER` / `DECISION` / `INFERENCE` / `ASSUMPTION` / `UNKNOWN` / `REJECTED` 分栏记账。
4. 冻结后**严禁暗改期望表迁就图纸**。如果确实发现 01 意图本身错了需要改：把当前版归档保留，回 01 新建 `intentVersion+1` 并写明变更依据（源/意图变从 01 重来），不得直接改旧冻结文件后谎称一直没变。

---

## 4. 阶段 02-A：画法组织（写 `drawing-plan.md`）

> 先想清楚整页怎么读、怎么分岛、线/标签/旗怎么分工，再进入 §5 选落图通道。按 `drawing-plan.template.md` 逐项填写，02-A 不急着动宿主画布。

### 4.1 分岛第一问：两岛之间有没有铜？

- **有铜 → 同岛**：直接铜连接的功能主链/有铜功能链归同一个功能组（module）。跨模块铜导线会被 700AN **硬拒**（`draw-agent-assets.md:262`：声明与实际跨模块导体双硬拒），页级 `flow.mainPath=true` 的跨模块边编译前具名拒绝——**`mainPath` 不是跨岛连铜的例外**。遇到这种硬拒，正确反应是检查「是不是本来就该合岛」或「这段跨岛关系是不是该改成标签/旗」，不是拆岛换名硬塞铜线。
- **无铜 → 靠名字**：跨岛信号用网络标签（限白名单），电源/地用旗标。跨岛不拉长导线（S-15：跨岛连接 0 条长导线，靠名字；S-12 强形式「跨岛必断」）。
- **拆/合岛前必写三句话**（SKILL §2）：① 功能理由（这组器件在电路上是什么功能、为什么同属一组）；② 空间/信号关系（与宿主岛的位置关系、跨岛信号边界、两岛有没有铜）；③ 预期图形结果（读者应看到什么：成对并列、同一行、旗分布、桩长节距）。只写「这样编译能过 / 能绕约束 / 排得下」= **禁止提交**。
- **核心与附件归属**：
  - 附属支路（上下拉、去耦、钳位、检测等）优先留在宿主岛；必须分开时写显式 `attach` 或等价归属关系，不留无约束孤岛（SKILL §2）。
  - `functional` 卫星岛（有自己名字但不是第二个 `core` 的功能支路岛，如主开关/辅助供电/整流/反馈等功能支路）必须满足：`owner` 写在该组 `core` 岛里的件上，且与卫星共享至少一条网；`kind`/`role` 分工：`role` 取 `primary`/`secondary`/`feedback`/`control`，`kind` 为 `core`/`functional`/`decoupling`/`bulk`，其中 `decoupling`/`bulk` 只限电源，`functional` 允许信号网与多脚件（SKILL §0A）。
  - `modules` 的 `parts` 与岛声明保持一致；多 group 页面装配只有限合成回归证据（合成两组回归），不承诺任意多 group 页面（SKILL §0A.3）；若多 group 编译失败，优先收敛为单模块受控路径或报受阻，不硬凑多 group assembler。
  - `islands[].side` **只把该岛页级槽位移一列或一行**，不改 `parts`/`owner`/`kind` 功能归属（SKILL §0A）。

### 4.2 主链、读向与 `mainPaths` / `seriesBranches` 合同

- 先写清主功率链或主信号链的阅读方向（例如左进右出、输入侧在左输出侧在右、供电从上到下——按电路物理性质定并写出理由），以及反馈/取样链相对主链的位置。`docs/draw.md` 样式与 P7 拒收清单重点盯：岛内短网误打标签、桥式整流输入/输出方向、反馈读向、地旗对称、连接器间距、电阻支路无故折线、电源链顺序与岛间净距。
- **`mainPaths` 用法**：表达岛内主链阅读顺序（`id`、`chain`）。`part-first` 的 `mainPaths` 只收**奇数步**：形如 `part — net — part …` 且以 `part` 结尾，偶数步按 path id 具名拒绝（SKILL §0A.3）；`chain` 元素用 `part:<REF>` 与 `net:<NET>` 前缀格式（SKILL §0A.2 示例）。
- **离轴第三脚取样 / 附件外接 → `attachments`**：当一条链中间网络还接了第三只脚（典型是分压中点接取样脚），用 `mainPaths[]` 的可选 `attachments` 表达。每项**恰好三键** `part` / `pin` / `side`，其中 `side` ∈ `left` / `right` / `top` / `bottom`，指**宿主本体所在侧**。解释器自己选合法姿态并把该脚坐到中间网；**禁写坐标、`offset`、`gap`、`rotation`、`mirror`**（SKILL §0A）。
- **`seriesBranches` 只给两件 `private-middle` 链**：读作 `from → parts[0] → middleNet → parts[1] → to`，五键封闭为 `id`、`from`、`to`、`parts`、`middleNet`（`presentationspec.py` `SERIES_BRANCH_KEYS` 实核）。若中间网有第三个脚（三脚取样中点），V4 会以 `circuit-invalid` 拒掉整页——这是保护不是缺陷；**改用 `mainPaths` + `attachments`**，绝不放宽 V4、删臂或拆名改网表（SKILL §0A）。
- **可选上游显式声明补全 `enrich_auto_first_draft`**（SKILL §0A.4）：若你希望显式声明 `labelPolicy.highFanout`、干净三件模块的 `seriesBranches` 或 `host_text` 来辅助首稿，可显式 opt-in 调用生产纯函数 `enrich_auto_first_draft`（`src/boardwise/engines/intentproposer.py`；歧义自动 abstain，不写坐标/锁，不覆盖已写分支）。它不改变 `draw propose` 默认草稿合同；用了它必须在报告写「显式上游声明后的自动编译结果」，不得写成零声明裸编译默认能力，也不得把它的结果冒称真机三关已过。

### 4.3 成对与同类支路一致性（SKILL §3）

- 默认四一致：**同向、对齐、等节距/等桩长**；标签阅读方向一致且贴着自己的引脚；`GND`/电源处理一致（同侧、同型旗标）。
- 信号型成对二端支路（例如对称的下拉支路）在宿主连接为水平时**默认横向、shared pin 朝宿主**；供电去耦保持其功能支路的阅读方向，**不得借「统一」把所有二端件一律旋转**。
- 同一器件上的一对对称差分/信号脚必须等桩长；镜像组可以采用不同扇出深度，但不得让对内一长一短。避让先成对联合选档再验碰撞，不逐脚各选各的碰运气。
- 需要不对称时，必须写出电路或可读性理由并写进 `drawing-plan.md` / 规格，**不允许由局部搜索偶然决定**。这是原理图阅读一致性，不是 PCB 差分等长/阻抗规则，别错误推广。

### 4.4 连接表达三层裁决：实线 / 标签 / 旗标

| 场景 | 用什么 | 核心规则与对应样式号 |
| --- | --- | --- |
| **岛内短网、有铜功能链** | **实线（连续铜）** | 先直出后弯折（S-22）；100% 横平竖直（S-08）；少拐弯（S-09 目标 ≤1 弯/根、上限 2 弯）；不穿器件画框（S-10）；交叉趋零（S-11 目标 0，上限实际受检导线段数 2%）；同网两端近距拉线（S-12 参考 ≤~100；无名短网典型 ≤4 脚且跨度 ≤~100，S-19）；每坨连通导线恰好挂一个名字（S-14：箱数 = 名字数）；不主动脚对脚零长顶死（S-13 只许当读法） |
| **跨岛 / 长距信号（限白名单）** | **网络标签**（挂在导线短桩上的 `NET` `ATTR`） | 跨岛信号只走白名单标签（S-15）；标签贴**自己短桩外端点旁**，不掉行间空档；标签成对出现 ≥2 处才是路标（S-17，单处标签=悬空网报 lint）；同一束信号标签对齐成一列（S-18）；同名但不连续的每段导线都有名字，不为了全模块去重把长线变成无解释裸桩（SKILL §5A） |
| **电源网与地网（`power`/`ground` 名单）** | **旗标**（带非空 `Global Net Name` 的 `COMPONENT`） | 一律旗标、**禁网络标签**（S-16，含自定义电源轨）；**不拉全板母线**；一个旗可汇聚多个就近引脚（岳裁黄金板常态），但聚簇看语义与视觉、看两条支路挂旗导线终点之间的**最短合法正交绕行路径长度**（绕开器件、文字、旗、其它线与禁入区，不可达记 `∞`，禁用焊盘欧氏距离或两线任意点最近距离），A–B 近、B–C 近不构成 A/B/C 共簇理由；成对但独立的支路默认各自本地旗，并联支路共同供电/回流端可入共簇候选（SKILL §5A）；不同隔离域地网绝不共享旗/竖干 |

补充硬规矩：
- **引脚直出（S-22 / SKILL §4A）**：从引脚尖端起首段沿自身朝外轴连续正长度直出后才弯折；禁脚尖立刻垂直拐弯、禁象征性短桩后马上折返；**线压字时挪线，不挪标签**。同一引脚两条以上导线若按各自方向直出会共线重叠时，先形成一段**共享直出干线**再在明确结点（T）分支；禁静默共线重叠，也禁为避共线在脚尖急折。窄锚共享规则（700AF：分支起点落在唯一同网 sibling 内部顶点派生 `LayoutJunction`，或终点接唯一未受影响同网既有端点）与 live 验收边界见 SKILL §4A——离线/fake apply 证过不等于 live 已验收，写显式 `wirePaths` 的人对首段方向负责。
- **S-22 与正交没有完全被机器自动覆盖**：`draw lint` 的 `L13-non-orthogonal`（S-08 斜线 ERROR）与 `L13-crossing-budget`（S-11 交叉预算 ERROR）只管对应几何谓词；脚尖直出方向、正长度自然度主要靠你亲看原生 PNG 检查（SKILL §4A：`ok=True`、逐脚全通、`draw lint` 干净都不代表 S-22 已过）。

### 4.5 旗、线、标签、文字与坐标几何铁律（最易踩的格式坑）

- **5 网格**：`LINE` 端点、旗锚、标签坐标取 **5 的倍数**（原生网格 5，防 `NETOBJECTONGRID` 警告）；`--dx`/`--dy` 平移量也必须是 5 的整数倍（`edit plan --move` 机器强校验）。
- **Y 轴与旋转方向**：立创图纸 1 单位 = 10 mil = 0.254 mm。`.esch2`/`.epru` 存储坐标 **y 向下**（页内 record y 常为负值，如 `[-H, 0]` 附近），boardwise 文件/画布空间 **y 向上**；`stored_y = -canvas_y` 只在 parser 边界取负一次，绝不两边来回取负。编辑器 API `rotation` 与文件/`LayoutPlan` 角方向相反，统一走现有 `editor_pose()` / `_editor_rotation` 转换；`transform_point` 是**先旋转后镜像**（坑 29）。`PIN.rotation` 在符号 `PIN` 记录里是 y 向上「从连接点指向本体」的角度（如左 0 右 180），与编辑器实例旋转不是一回事——以实测 `component_pins` 回读为准。
- **旗 `Name` 显式绝对坐标**：离线或局部改旗移动了旗 `COMPONENT.x/y`，必须同步把它的 `Name` `ATTR.x/y` 写成**非空绝对坐标**（`x/y=null` 会让字留在旧位置而横杠移走）。仅对标准 `rotation=0` 未镜像形：GND 锚在引脚顶端时 `Name` 写 `(fx, fy-25)` `align="CENTER_MIDDLE"`（导线从上方或沿 `y=fy` 水平接入，不从下方沿 `x=fx` 穿过文字）；Power 锚在引脚底端时 `Name` 写 `(fx, fy+15)` `align="CENTER_BOTTOM"`（导线从下方或水平接入）。非标准姿态按实测 profile 处理，不手猜偏移。
- **旗的网名与字形名**：`.esch2` 里旗标是带非空 `ATTR key="Global Net Name"` 的 `COMPONENT`；`sch.geometry` 里 `netflag.Component.name` 是**字形名**（如 `Power-5V`/`Ground-PGND`）不是网名（坑 51）。`place_power(kind=...)` 在 V4 可能对电源轨统一落 `Power-5V` 字形、把真实网名放在 `Global Net Name`——核对旗网络时读 `Global Net Name`/`Net`/`Name` 属性，不看字形名。
- **网络标签的电气与可见性**：网络标签是 `WIRE` 的 `ATTR key="NET"`（`value` 是网名，`x/y` 非空才可见），**不是 `TEXT`**。`NET` 归属看 `ATTR.parentId`；离线改标签 `x/y` 不改电气归属，但标签字必须落在**自己的导线短桩外端点旁**，掉到行间空档会让读者误读（S-14/§5A）。
- **禁把装饰文字当标签**：bridge `sch.place_text` / `.esch2` `TEXT` 只是装饰文字、**没有电气连接**，永远不能拿 `place_text` 代替网络标签或旗标。
- **宿主 `createNetLabel` 会自动补 stub**（SKILL §5C.3 / 坑表）：离脚调用 `createNetLabel` 时宿主会自动长出一段 stub 导线；`created/missing=0` 不证明没有跨网共线、压线或压件。优先由规划/落图通道放好短桩再把标签放在短桩端点旁，落完看图核对。
- **位号池与 `R?` 暂位号**：手放件在分配位号前先落成 `R?` 等占位（坑 38）；`plan` 与 `apply` 之间位号池可能变（坑 37）；保存时宿主可能为全工程唯一性重编号（见 §6.4）。不要把 `plan.target.pageUuid` 当本页身份（§5C.1），也不要把保存前位号表直接当保存后真值。
- **标题栏禁地与实测图幅**：图框是一条 `COMPONENT`（`doc0` 常含 `TABLE`），census 数业务件时排除图框，也别把旗 `ATTR["Device"]` 当业务件判据。标题栏 keepout 用 `core/pageframe` 从 sheet attrs 实测的矩形（**700×180 `TABLE` 尺寸体系**，不是老 `layout.TITLE_BLOCK` 320×100）；`preflight` 从真实页读 `Width`/`Height`（读不到 `page-size-unreadable` exit 4，**不默认 A4**）；`draw.md` §Project-file generation route 与 S-01 要求内容不进标题栏矩形、图下方留约 15% 空白。
- **文字不隐藏与朝向**：文字全水平优先（S-20 默认位号在器件框左上角正上方、值在左下角正下方；密集水平 R/C/L 二端支路变体仅按 `docs/schematic-style-spec.md` S-20 注记规则使用，不做自由方位搜索）。**任何器件位号永不隐藏；R/C/L/IC 的位号和值永不隐藏（S-21、岳裁）**，其余文字默认也全部可见，拥挤时调间距或调整合法文字侧位（`textPlacement`/`partTexts`/`PlanAttributeMove`），绝不靠删字/藏字过闸。

### 4.6 双真相与防重生成冲手改

把「逻辑/电气真相」（冻结 `design-intent.json`、`circuit.json`）与「画法快照」（当前受守卫器件位姿、导线折点、附件与文字位姿、变更记录）分开保存。若后续需要重跑底稿生成（而不是做局部受守卫调整），必须做**增量对账**：保留已锁/手改合法位姿与文字偏移，已删件清线，新增件放合法空位，换网改连线/标签；无法对上的项逐条具名报告并停下裁决，**绝不静默重排覆盖**（总纲 §3.1 双真相）。用户锁在 `design-intent.json` 写明是锁姿态还是锁网格（`presentationspec.py` 的锁键为 `partId`/`x`/`y`/`rotation`/`scope` 等合同字段，用前读源码确认语义）。

---

## 5. 阶段 02-B：按实证能力选择落图路径并执行

> 本节是 G02/G03 实测后的真实能力地图。别被旧手册里「官方 CLI 一键新建 `.eprj3` 再离线写 `.esch2`」一句话带沟里：那条路今天有「第一公里」断点。按**输入条件与题型特征**选路，不背题型模板。

### 5.1 路径选择与决策表

| 路径 | 适用输入条件与场景 | 前置准备 | 受守卫强度与证据等级（截至 G02/G03 实测） | 主要断点 / 今天不能干什么 | 今天怎么用 |
| --- | --- | --- | --- | --- | --- |
| **P-b：受控辅助草稿 + `agent-adjusted` 精修**（`profile → draw preflight → draw compile → draw plan → draw apply` → 原生 PNG → `agent-adjusted` 修） | **可选辅助草稿器（2026-12-27 轻量化转型后降为可选，不再是从零首稿默认主链）**（原 G03 P-b）：目标页在已授权活页（单页优先，或经任务明确允许的 `--new-page` 单页），电路可整理为 `CircuitSpec` + `PresentationSpec`，能拿到并真机校准 `SymbolProfile` | 冻结 01 意图与 `circuit.json`/`presentation.json`；Stage B 校准 profile；目标页在 daemon 写白名单且任务 `allow_bridge=true`；`preflight` 实测图幅通过 | **强守卫闭环**：`preflight` 查身份/图幅/位号池/写授权；`draw apply` 内部做守卫、`already_applied` 零写、放件→逐件 `component_pins` 对 `dx/dy`（不符不画线）→画线→放旗→netlist/canvas 双回验→review ERROR 阻 save→save→原生 `export.render`。`--help` 本批 exit 0；`compile` 在测试夹具上离线实测 exit 0 `ok=true`（但 `delivery.ok=false`）；`plan/apply` 本阶段未实跑真机写（历史链证据另记） | 只吃编译产出的 `draw-module` 计划，**不接任意手摆坐标**；对完全陌生自然语言电路 `compile` 能否 `ok=True` 是最大未实测未知数；多 group 整页拼装仅有限合成证据 | 仅在需要自动草稿时按 §5.4 跑离线 `compile`（已减重为只硬拒 5 类硬 kind）；**从零首稿默认走 §5.6 (1a) 轻量 `agent-adjusted`**（紧凑提案 → `draw plan --agent-proposal` → `draw apply`） |
| **P-a：`.eprj3` 离线工程手册路线 + `eprj3gen` 后处理** | **今天只限已有合法 `.eprj3` 容器与页骨架**（或已按 G08 专项授权由在线 `createProject` 建好空白容器/页）时的离线旗名同步、5 网格审计/吸附、库前缀块补齐与 Gate 1 审计；或任务书明确要求并具备上游合法页骨架时 | 已有合法 `.esch2` 页记录流；库前缀 `SYMBOL`/`DEVICE` 块由调用方自带；`sheet attrs` 可读 | `sync-flags`/`grid-audit`/`snap-grid`/`audit-page` 离线探针实测（见 §5.2 退出码）；`format validate` 有历史 0E/0W（徽章）与 0E/1W（缺 `CANVAS`）证据，**G02 本机传输未拿到成功回执** | ① 官方 CLI **没有 `project create`**；② `eprj3gen` 不是构件生成器（不产 `COMPONENT`/`WIRE`/`LINE`/`NET ATTR`）；③ 手写 `<meta>||<body>|` 撞 §0.3 手搓序列化红线；④ `audit-page` 有两处已知 ⑦ 缺陷 | **禁止**为了纯离线从零多页而手写 `<meta>||<body>|`；有现成合法容器时只做后处理与审计，从零首稿优先走 P-b 或报容器断点 |
| **P-c：bridge 活页原子 `sch.place_*` 局部补缺（或岳专项批准对照）** | ① P-b 落图后的**局部补缺**：`moveblock` 窄集外的 NC 叉、个别漏旗/标签或少量局部短导线；② 经岳/任务书专项授权的单活页对照实验 | `bridge-real` 锁 + `allow_bridge=true` + 写白名单 + R1 身份核对；先契约实测 profile 与 `component_pins` | **单动作强、整组弱**：每个原子动作有页身份/白名单/参数闭键与写后回读（`place_wire` 验 `net`/`landed`，`place_power` 验 `verified`，`place_netlabel` 三态 `landedAnyway`）；但跨原语无整组 `moveblock` after-proof、失败不自动回滚。本阶段仅源码与 `--help`/目录核实，未实跑真机写 | **禁用它拼装新多页工程**（`docs/draw.md:67`）；禁脚本化成手摆全图坐标生成器绕开 plan/apply（AGENTS §0.3）；超时 `landed:null` 盲重发会叠件 | 仅作 P-b 之外的窄补缺或专项授权对照；严格按 §5.5 五条纪律执行并记独立台账 |
| **轻量整图首稿主链 vs 局部修图边界** | **从零空白页首稿主选 `§5.6 (1a)` 轻量 `agent-adjusted` 整图提案**（`draw plan --agent-proposal` 直译 `draw-module` 接 `draw apply`，2026-12-27 已在 V4 `test v4` 新建页真机闭环验证）；而 `agent-adjusted` 的 `move-propose`/`moveblock` 与 `edit plan --move` 只做**已有图元局部移动** | 整图首稿：冻结电路与实测 `profiles` + 紧凑座位提案（去耦贴电源脚、同组靠拢、不堵信号走廊）；局部移动：live v1 工作单 | 整图首稿终闸只硬拒 5 类硬 kind（网表分区/NC/穿本体/出框/用户锁），其余 `soft:`；局部 `move` 离线 after-proof 充分，live 受 v1 守卫约束 | 局部 `move` **不能无底稿起图**；局部 `move` 对可保护的带旗（netflag）附着线原地保旗并把旗锚点纳入重画必经顶点（不可读 netlabel / 脱旗 / 短接仍拒，见 §5.6 (2)(4)）；`edit preview/apply` 拒绝 `draw-module` | 空白页整图用 §5.6 (1a)；局部微调与窄补缺见 §5.5/§5.7 |

### 5.2 `.eprj3` / `eprj3gen` / 骨架初始化的真实边界（手册滞后处按此执行）

1. **官方 CLI 不能从零建 `.eprj3` 工程容器**（G02 静态核官方 4.1.123 `app.js` 命令树与 `openProject` 源码）：`lceda-pro` 没有 `project create` 子命令，`open --path <不存在路径>` 直接抛 `database not exists`。`docs/draw.md:67`「default to creating a standalone `.eprj3` project with the official `lceda-pro` CLI」与总纲 `:84` 对应半句属**手册口径失真**（GAP-08）。
2. **真实空白容器/页骨架初始化路径（须专项授权在线执行，属 G08 范畴）**：
   - 在已建立的官方编辑器 session 中经 `lceda-pro.exe invoke --session <sid> --code <窄固定脚本>` 调宿主 API：`eda.dmt_Project.createProject({projectFriendlyName: <点名工程名>, fileFormat: 'EPRJ3', ...})` → `eda.dmt_Schematic.createSchematic()` → `createSchematicPage(schematicUuid)` → `await eda.dmt_Project.waitForReady()`（依据 G02 `d1_official_createProject_via_invoke` 与 G03/STAGE2 H1；`fileFormat='EPRJ3'` 仅在客户端**半离线/全离线模式**生效，在线云模式会被忽略，开跑前须由主代理向岳确认模式）。
   - 或在已授权目标工程活页用 bridge `sch.doc.new`（`risk=create`；bridge 参数 `name` + `confirm:true`，CLI `bridge call` 另带 `--yes` 预确认 create 档，见 §5.5）。注意坑 24：`draw apply --help` 实测说明宿主可能忽略传入的页名（`--page-name` 只是 cosmetic），**页 uuid 才是身份**，建后用列表回读确认 uuid。
   - 这类初始化会创建/改变宿主工程，且原生 `invoke --code` 不经 boardwise `ChangePlan` 守卫——**只有任务书/岳明确授权骨架初始化并在 `bridge-real` 锁内才可做**；普通 A 绘图子代理绝不自行调 `invoke` 写画布。
3. **`eprj3gen` 只有 8 个本模块公开函数，全是后处理/审计**（G02/G03 实测 `inspect` 过滤 `__module__ == 'boardwise.engines.eprj3gen'` 且非下划线恰 8 个）：
   - `render_esch2_text`（`eprj3gen.py:264`）：**名字像生成器但不是**！只从 `payload["text"]` 取出已序列化字符串返回；给它传 `records` 实测抛 `TypeError: payload does not carry serialized .esch2 text...`。
   - `sync_flag_name_attr` / CLI `sync-flags`（`:354`）：只把已识别旗的 `Name` `ATTR` 写成显式绝对坐标与对齐（GND `(fx,fy-25)` `CENTER_MIDDLE`、Power `(fx,fy+15)` `CENTER_BOTTOM`）。**`sync-flags` 不是换旗**，不改网名、不改 `parentId`、不换符号；**未识别旗 `checked=0` 仍可能 exit 0**（G02 实测不完整旗静默 `checked=0`），所以必须检查 summary 的 `checked`/`updated` 字段并看原生图。
   - `audit_grid5` / CLI `grid-audit`（`:571`）与 `snap_to_grid5` / CLI `snap-grid`（`:599`）：审计/吸附已有页坐标到 5 网格。
   - `ensure_flag_library_blocks`（`:714`）：补齐旗标前缀库 `SYMBOL`/`DEVICE` 文档块（**块内容映射须调用方自带**，它只补缺失库块；**只有模块层 Python 函数，当前没有 `draw eprj3 ensure-lib` CLI 子命令**——`docs/handoff.md` 也明确写 `ensure-lib`/`place-labels` 留模块层）。
   - `conservative_text_box`（`:889`）与 `plan_label_placement`（`:1196`）：文字盒估算与标签位置建议。`plan_label_placement` 的请求项必须按 docstring 传 `{"id","text","kind":"stub"|"bus","tip":(x,y),"side":"left"|"right","carrier":wire_id,...}`，障碍 `wires` 传 `{"id","segments"|"points"}`、`bodies`/`refdes_boxes` 传 `{"id","box"}`；传错键（如随手传 `net`/`anchor`）会静默退化成 `empty-label-text`/`wires:0`。输出 `boardwise.eprj3LabelPlan/1` 只是建议 JSON，**不会写回 `.esch2`**，且同样只有模块层函数、无对应 CLI 子命令。
   - `audit_esch2_page` / CLI `audit-page`（离线 Gate 1 审计；2026-12-26 已修复负 y 画布框映射与同 `lineGroup`/JUNCTION 并查，剩余口径见 §6.2）。
   - **结论**：把「器件 + 坐标 + 旋转 + 导线折点」写成 `.esch2` 的 `COMPONENT`/`WIRE`/`LINE`/`ATTR` 新实例，当前没有受守卫离线生成器（GAP-12 ⑥）。**绝对不要自己写一次性 Python 脚本手拼 `<meta-json>||<payload-json>|` 行去造器件或连线**——那同时违反 `AGENTS.md` §0.3 与总纲 §2.2.3（禁自搓底层序列化/手摆全图线段坐标生成器）。需要从零出器件和线时走 P-b（`draw plan/apply` 受守卫落编译 `draw-module`），P-b 也落不了时按 §5.8 合法退出。

### 5.3 契约实测先行与落图六步顺序

**契约实测先行（AGENTS §0.5，违反即容易整批返工）**：在向页面批量下发器件坐标、旋转角或脚号归属前，先在真实宿主采样核对：
1. **先放一个最小样例**：在已授权目标页合法空位先放 **1 个核心器件**（或核心 + 一个最简连接单元），不要一上来铺满全图。
2. **实读回执核契约**：立即用 `sch.component_pins`（或宿主 `getAllPins`）与 `sch.geometry`（`bboxIds`）回读这个样例：
   - 每个脚的**实际坐标**、朝向（`tip`/`direction`）与 `SymbolProfile` 里声明的 `dx/dy` 是否一致；
   - `rotation`（API 角 vs 文件/LayoutPlan 角）与 `mirror`（先转后镜像）在宿主里真实转到了哪个方向（尤其 90°/270° 与镜像复合，不外推公式）；
   - `Designator`/`Value` 文字框实际落点、native symbol art 形状与 Y 轴正负方向。
3. **核对一致才批量下发**：把实测偏差写回校准后的 `profiles.json` 并更新 `design-intent.json` 的 `symbolProfiles` 记录（重算哈希与说明）；若样例位号被宿主临时命名或分配了非预期位号，记录 `primitiveId`/`UniqueId` 与位号映射。

**落图顺序（六步，优先交给 `draw apply` 守卫链自动保证 2–4 步顺序）**：
1. **骨架与身份核对**：核对 `projectUuid`、页 `uuid`、活页 `preflight`（实测 `Width`/`Height`、`pageBox`、标题栏矩形）、空白页初始 census（或既有底稿快照哈希）与项目级位号池。
2. **核心与附件放置**：按功能岛/模块放核心与卫星附件，放件后先核 `component_pins` 回读脚尖 `dx/dy`（`draw apply` 内置此检查：**不符不画线**）。
3. **连线**：连接岛内实线与主链（正交、S-22 先直出后弯折、同脚分支先共享直出干线再明确结点 T）。
4. **旗标与网络标签**：放电源/地旗（按 `power`/`ground` 名单与 `Global Net Name` 核对），放跨岛信号标签（限白名单、贴自己短桩）。
5. **文字**：核对/调整位号与值位置与可见性（`PlanAttributeMove`/`sch.move_attribute` 等），位号与 R/C/L 值不隐藏。
6. **全图自检**：进入 §6 四层自检与首稿封存。

若中途失败或超时需要断点续画（SKILL §5C.6）：**先回读现场前缀**——零器件续线计划会被拒；从失败索引起用同一受守卫单动作接口继续，**不重建已确认器件、不重放已确认导线**。任何 timeout/disconnect 退出码为 `3`（`unknown`）时按「不知道落没落上」处理：先回读页面，绝不盲目重试（坑 10/46）。

### 5.4 P-b 主路径：命令模板、参数核对与回执判读

以下所有 `boardwise` 参数均在 `cli_help_receipts.json` 现场 `--help`（exit 0）核实。尖括号 `<...>` 是待替换占位符。

#### (1) `draw preflight`（只读前门，live 页绑定落图前必跑）

```powershell
boardwise draw preflight --project "<逐字目标工程名或UUID>" --page <目标pageUuid> --json <预建目录/preflight.json>
# 若任务书明确授权在目标工程新建一张页，可加 --new-page（表示本运行意图新建页；页 uuid 以建后回读为准）
```
- 可选参数（均已核实）：`--instance <windowKey>`（多窗口精确定位）、`--port <端口>`（默认 61190）、`--layout <PATH>`、`--keep-names`（预演按 spec id 名检查）。
- 通过判据：`exit 0`、`ok=true`、schema 为 `boardwise.draw-preflight/1`、含有效 `pageUuid` 和实测 `pageBox`。`--json` 必须在子命令后（`boardwise draw --help` 无全局 `--json`）。
- 退出码与拒因（`docs/draw.md:57-61` + SKILL §8）：`exit 0` 全部检查通过且 `nextCommand` 给出带 `--preflight` 与实测 `--page-box` 的建议命令；`exit 2` = live 环境/输入读不到（daemon/connector/身份等）；`exit 4` = 图幅不可读（`page-size-unreadable`，真实页未给可用 `Width`/`Height`）、身份/授权/空白页歧义等拒绝。
- **硬红线**：`preflight` 非 `ok=true` 时**停止排查原因**，严禁手工传 `--page-box` 绕过、严禁默认 A4。`draw apply --help` 实测说明即使传了 `--page-box`，落图时读不到真实 sheet 仍会以 `landing_sheet_unreadable` 拒绝，声明不一致以 `landing_sheet_declaration_mismatch` 拒绝。

#### (2) `draw compile`（离线试候选，辅助草稿不是交付）

先预建输出目录（G02/G03 实测不预建 `--json` 父目录会 `exit 5`，报错原文 `draw compile does not create output directories`）：

```powershell
New-Item -ItemType Directory -Force -Path <候选输出目录> | Out-Null
boardwise draw compile --circuit <circuit.json> --presentation <presentation.json> --profiles <profiles.json> --preflight <preflight.json> --out <候选输出目录> --json <候选输出目录/result.json>
```
- 参数核对：`--circuit`/`--presentation`/`--profiles` 必填；`--preflight` 是 preflight 的 `--json` 报告；`--out` 是**预览输出目录**（放 SVG 预览与 LayoutPlan 等候选产物，**不是 `.esch2` 页文件**），`--json` 是机器结果文件路径；`--page-box X0,Y0,X1,Y1` 若显式给必须与 preflight 一致。
- 回执判读（别只看 `ok`）：
  1. 同时看 `ok`、`delivery.ok`、`delivery.status`、`delivery.visualReview`、`delivery.scope`。G02/G03 实测即使 `ok=true`，候选也固定是 `delivery.ok=false, status="unverified", visualReview="required"`（单模块 `scope` 常见 `single-module`）——它只是草稿。
  2. 看 `route`：缺省/正常编译记 `automatic`（若返回 `recovery.route="agent-adjusted"` 或 `ok=false`，按 §5.8 处理，**不要对空白页去跑 `move-propose`**）。
  3. 检查 `readability.check` hard=0、声明文法 `check_grammar` 无未解释违规（SKILL §4.4/总纲 §4.4 Gate 1）、S-22 沿脚轴首段直出与文字框碰撞（显式检查，不能假定 `ok` 自动覆盖）、P44 功能关系四项与距离/跨度诊断读数。

#### (3) `draw plan`（从编译候选产 `draw-module` ChangePlan，live 重读页）

```powershell
boardwise draw plan --circuit <circuit.json> --presentation <presentation.json> --profiles <profiles.json> --preflight <preflight.json> --page <目标pageUuid> -o <目录/plan.json> --json <目录/plan_result.json>
```
- 参数核对（`draw plan --help`）：`-o` 与 `--out` 同义，**在这里写 ChangePlan JSON 文件路径**（注意与 `draw compile --out <目录>` 不同！别把一个目录塞给 `plan -o` 或把文件路径塞给 `compile --out`）；`--json` 写机器结果摘要。
- 可选参数：`--candidate <N>`（选编译候选，默认 0）、`--lcsc <REF=C号>`（补电路未给 LCSC 的器件）、`--value <REF=值>`（补值）、`--keep-names`（按 spec id 落位号而非新分配——仅在任务明确允许时使用，并记录映射）、`--project`/`--instance`/`--port`（窗口路由）。
- `--layout <PATH>` 变体：接受已保存的 **PageLayoutPlan**（`draw plan --help` 写 Preflight this saved PageLayoutPlan；`draw-agent-assets.md:185` 注明 `draw plan --layout` 只接受 PageLayoutPlan，单 module candidate 走 `--candidate` 路径），文件选定候选后不再重新编译。同样要带 `--preflight`。

#### (4) `draw apply`（受守卫落图执行器）

```powershell
boardwise draw apply <目录/plan.json> --page <目标pageUuid> --render <目录/apply_native.png> --out <目录> --json <目录/apply_result.json>
# 若为未绑定页的离线计划且希望额外防手改守卫，可加 --expect-census <前次回执的页census_SHA256>
```
- 位置参数 `plan` 必填（`draw apply --help` 原文：`plan  The ChangePlan JSON draw plan wrote.`）。
- 其它已核实参数：`--circuit`/`--presentation`/`--profiles`/`--layout`（传入后做 stale 重哈希/库几何守卫）、`--render`（指定验收 PNG 输出路径，通道为 `export.render` 文档渲染）、`--out`（未给 `--render` 时渲染落盘目录，默认 `outputs/054_apply`）、`--json`（结果 JSON）。
- `--new-page` 与 `--page-name` 的互斥铁律：`--new-page` 仅在计划未绑定页**且未给 `--page`** 时创建新页（内部走 `sch.doc.new` `create` 动作），若计划已绑定页或同时给了 `--page` 会 **exit 5 拒绝**（一次运行不能既落已定页又建页）。宿主可能忽略 `--page-name`，以回读列表中的页 uuid 为准。
- 内部执行顺序与守卫（`--help` 原文）：先做 spec digest/layout digest/库几何表/页身份/primitive census 守卫（任一失败**零写入**）；再查计划后置条件（已满足则 `already_applied` **零写**）；然后放件、**在任何导线之前**按期望偏移回读 pins（`component_pins` 对 `dx/dy`）→ 画线与电源轨旗 → 编辑器网表与画布双腿回验 + 新导出审查范围与 findings 单向规则（**ERROR 总是阻止保存**）→ 保存 → `export.render` 渲染。
- 退出码（`draw apply --help` 原文）：`0` 已落图（或 `already_applied`）/ `2` 承诺效果不在 / `3` 状态不可陈述或回读不一致（`unknown`，先回读不重试）/ `4` 守卫拒绝 / `5` 计划不可用。
- `--force` 边界：`--force` 只放「全是 WARN 的新增 finding」去保存，ERROR 仍停；被放行的 WARN 会记进 `findings.forcedWarns`。**本 SOP 默认禁止主动加 `--force` 放 WARN 凑过**（除非任务书明确点名允许并逐条申报理由）；绝不拿 `--force` 掩盖真问题。

### 5.5 P-c 受限原子补缺：bridge 动作、参数与五条防叠件纪律

`boardwise bridge call` 调用形式（`bridge call --help` 已核实）：
`boardwise bridge call --action <动作名> --params '<JSON参数对象>' [--read-only] [--project <工程名或UUID>] [--instance <windowKey>] [--yes]`。
- `--read-only` 会在 daemon 层拒绝任何目录风险档不是 `read` 的动作——**只读核查身份/引脚/几何时务必加 `--read-only`**，从机器上防止误写。
- `--yes` 是 CLI 层为 `create` 风险档动作预确认（否则 daemon 回 `CONFIRMATION_REQUIRED`）；部分 `create` 动作在 bridge 参数层还要求 `"confirm": true`（如 `sch.doc.new`）。按实际动作合同把该带的都带齐，不带 `--yes` 去碰写动作。

下表动作与参数来自 `docs/bridge.md`（行号见 G02/G03 核对）与 SKILL §5 及 bridge 目录（`bridge --help` 离线实测列出）：

| 动作 | `risk` / 确认 | 关键参数（JSON `params`） | 写后回读与已知习性 |
| --- | --- | --- | --- |
| `doc.list` / `sys.identity` / `document.current` | `read`（加 `--read-only`） | `{}`（或按目录） | 核工程名、`projectUuid`、活动页/文档焦点；多窗口加 `--project`/`--instance` |
| `sch.component_pins` / `sch.geometry` / `sch.readback` | `read` | `sch.geometry` 用 `{bboxIds:[...]}` 取本体框；`sch.readback` 焦点须是原理图页（否则 `PAGE_MISMATCH`） | 放件后读脚尖坐标与位号/值；`sch.geometry` 无 `pageUuid` 参数（坑 44），读的是焦点页，先确认焦点 |
| `sch.doc.new` | `create`，`confirm:true` + CLI `--yes` | `{"name":"<页名>","confirm":true}`（及目录要求的 project 定位） | 宿主可能忽略页名（坑 24），从 `doc.list` 回读新页 `uuid` |
| `sch.place_component` | `write` | `lcsc` 或 `deviceUuid`+`libraryUuid` 或 `keyword`；加 `x`/`y`/`rotation`/`mirror`/`designator`/`pageUuid`/`timeoutMs` | 解析阶梯 `deviceUuid+libraryUuid → lcsc → keyword`（回报 `resolvedBy`）；手放件先落 `R?` 类占位位号（坑 38）；超时/`landedAnyway` 先回读 |
| `sch.place_wire` | `write` | `points`（折点坐标，5 网格）、`net`、`pageUuid` | 自带 `net` 与 `landed` 核对；导线接入后核触点与网络归属 |
| `sch.place_power` | `write` | `kind`、`net`、`x`、`y`、`rotation`、`mirror`（及 `pageUuid` 按目录） | 回读 `verified`；字形名可能是 `Power-5V` 而网名在 `Global Net Name`（坑 51），按属性核网名 |
| `sch.place_netlabel` | `write` | `x`、`y`、`net`、`pageUuid`、`timeoutMs` | 三态 `landed`/`landedAnyway`/失败；**离脚创建会自动补 stub 导线**，落完看位置是否压线/跨网共线 |
| `sch.set_pin_no_connected` | `write` | `pageUuid`、`parentPrimitiveId`、`primitiveId`、`expectedPinNumber`、`noConnected` | 前后核对 `expectedPinNumber`/`expectedNoConnected`，用于显式 NC 叉，别对未提及脚乱打 |
| `sch.move_attribute` | `write` | 目标父图元与 ATTR 身份 + 目标 `x`/`y`/`rotation`/`alignMode` 等（详见 `docs/bridge.md`） | 只挪**已有** ATTR 的位置/旋转/对齐/可见性，不改 key/value、不新建标签；写后回读 |
| `sch.set_component_attribute` | `write` | 单键属性修改 + 目标件定位 + `pageUuid` | `applied` 的含义是**回读匹配**；`clobberedOtherKeys` 非空要警觉；改值走它而不是 `move_attribute` |
| `sch.modify_primitive` | `write` | 图元 id 与位姿字段（`pageUuid`） | **位姿-only**，宿主不拖旧线（移动器件后旧线不会自动跟着走），`wire` 无 pose 被拒（坑 36）；移件优先走 `moveblock` |
| `sch.delete_primitives` | `write`（破坏性，先确认） | `pageUuid`、`primitiveIds`（列表） | **按单件逐个发**：坑 52 实测多个 part id 一次发必回 `delete returned false`，单发才成；坑 53 删除可能 10–40 s/件后台续删，超时先回读靠计数下降确认，绝不盲重发；`sch_PrimitiveAttribute` 不能按 id 删 |

**P-c 补缺强制五条纪律（G03 §6.3）**：
1. 写前在 `bridge-real` 锁内用 `doc.list` + `sys.identity` 核工程名、`projectUuid`、`pageUuid`（R1），并保存当前页 census 快照（图元 id、类型、位号、`UniqueId`、位置）落盘。
2. 分批放件后，立即用 `sch.component_pins` 回读脚尖坐标核对无误再画线；单步回执检查 `landed`/`verified`/`applied` 字段。
3. 每次 `place_netlabel`/`place_component`/`place_wire` 超时或返回 `landed:null`/`landedAnyway:null`，**先回读实际图元再决定下一步，绝不直接重发**（防叠器件/叠标签）。
4. 失败清理时**只清理本批新建且已记录 `primitiveId` 的图元**（按单件调 `sch.delete_primitives`），绝不按位号猜删既有器件。
5. 补缺完成后走完整持久化与三关（§6）：`sch.doc.save`（严格 `saved === true`）→ 关闭工程从磁盘重载 → Protel2 逐脚对拍 + `draw lint` + 原生 PNG。台账里记为 `bridge-atomic-patch`，**不伪称 `route="agent-adjusted"` 的 ChangePlan 账，也不混入纯 `automatic`**。

### 5.6 `agent-adjusted` 局部精修主链（C2 修图主链，不是白纸起图）

局部几何/导线修正的受守卫主链：**事实查询 → Agent 语义判断 → `draw move-propose` → `edit plan --move --work-order`（`moveblock` after-proof 与逐脚校验）→ 授权后 `edit preview` / `edit apply`**。

#### (1) 两个入口与 v1/v2 铁律

- `move-propose` 有两个互斥输入（`--help` 实测必填其一）：
  - **`--evidence <V4页证据JSON>` → 写 v1 工作单**（schema `boardwise.agent-adjusted-move/1`，mode `agent-adjusted`，status `proposed`）。**真机/live 执行走 v1 路径**：
    ```powershell
    boardwise draw move-propose --evidence <V4页证据.json> --designators <REF1,REF2> --dx <5的倍数> --dy <5的倍数> --reason "<语义与可读性理由>" -o <work-order.json>
    ```
  - **`--layout <LayoutPlan.json>` → 写 v2 离线工作单**（schema `boardwise.agent-adjusted-move/2`，绑定 5 个输入哈希），须同时给 `--circuit`/`--presentation`/`--profiles`/`--page-box`；它只供离线 `edit plan --move --layout ...` 预演，`edit apply` 会在 `_open_cli` 前按 `source.mode=offline-layout`、`source.idKind=layout-index`、`source.evidenceSchema=boardwise-layout-plan` 三重锚**拒绝离线计划执行**（`draw.md:503`、G02/G03 实测；删掉字段也绕不过，禁止尝试删锚绕过）。
- 已核实可选参数：`--presentation <PresentationSpec>`（用于成员归属证明与 `--strategy recompile-with-locks`）、`--strategy direct-move`（默认）或 `recompile-with-locks`（直接移动因旗/标签附着被拒时，把同组测得页位姿加位移写成页锁交现有 `PresentationSpec` 编译器；页锁只含测得位姿+位移、不含旋转，页面锁成员须整组齐给）。
- `move-propose` 自带校验很薄：`--help` 原文写明它只验证 designators、网格步长与语义理由，**目标是否被占用、网表同一性尚未证明，留给后续 `edit plan/apply --move` 判定**——不要因为 `move-propose` exit 0 就以为移动合法。

#### (1a) 整页初稿轻量主链：`draw plan --agent-proposal`（2026-12-27 新增，勿与局部 move 混用）

全新整页初稿不要走 `move-propose`（它只移动已有器件）。走轻量 `agent-adjusted` 初稿链：

```powershell
# 离线规划（不绑活页）：--page-box 与目标图幅一致；不带 --preflight
boardwise draw plan --agent-proposal <proposal.json> --circuit <circuit.json> --presentation <pres.json> --profiles <profiles.json> --page-box 0,0,1170,825 -o <plan.json> --out-layout <layout.json> --json <plan_summary.json>

# 活页绑定规划（--page 指定目标页 uuid；不要传别的页的 --preflight，图幅/keepout 由活页自读）：
boardwise draw plan --agent-proposal <proposal.json> --circuit <circuit.json> --presentation <pres.json> --profiles <profiles.json> --page <目标页uuid> --project "test v4" -o <plan.json> --out-layout <layout.json> --json <plan_summary.json>
```

- `proposal.json` 为 `plan_agent_adjusted_layout` 的输入提案：`parts` 给每个 `partId` 的 `x/y/rotation/mirror` 紧凑座位（**去耦电容贴对应电源脚 30–60 单位、同功能组间距 40–80、相邻 IC 中心距 100–150，不要隔 200 把图摊成一条长带**），电源/地只落旗标（S-16），内部信号默认铜线不具名（ruling A）。
- 产出的计划是 `kind="draw-module"`（`route="agent-adjusted"`），**只能用 `draw apply` 落地**（真实 usage：`usage: boardwise draw apply [-h] [--page UUID] [--new-page] [--page-name NAME] [--expect-census SHA256] [--circuit PATH] [--presentation PATH] [--profiles PATH] [--layout PATH] [--keep-names] [--render PATH] [--out DIR] [--json PATH] [--force] [--page-box X0,Y0,X1,Y1] [--project NAME_OR_UUID] [--instance INSTANCE_ID] [--port PORT] plan`），`edit preview`/`edit apply` 遇到它会 exit 5 拒绝。
- 落图后验收：宿主保存 → 关工程从磁盘重载 → Protel2/网表逐脚核对无错连漏连 + 原生 PNG 亲眼核对紧凑、少折角、无大回环（`draw lint` 作参考不一票否决）。
- **已实现的轻量机制（LW1-CORE，取代旧「`module_plan` 试跑 + 模型文字框硬墙 + 终闸全绿才 ok」）**：
  - **直译 `draw-module` 不经 `module_plan`（有标签也不回退）**：`plan_agent_adjusted_layout` 内部不再跑 `module_plan`；`_cmd_draw_plan_agent_proposal` 调 `drawapply.agent_direct_plan`，把 `layout.segments` 1:1 直译为无名铜线（标签载线由 `label_wire_indices` 识别并标 `LABEL_WIRE_PURPOSES` 中的载线 purpose）、`layout.power_symbols` 直译为 `Power`/`Ground` 旗（复用 `assign_designators`/`flag_kind`/`islands_from_circuit`/`_preconditions`/`_postconditions`），CLI 的 `plan_s01_notes`（`islandlayout.ISLAND_PAGE_KIND` 与 `pageframe.keep_out_note`）原样进 `change.draw_notes`。**不回退**：`layout.labels` 非空也不调 `module_plan`；`agent_direct_plan` 直接生成标签 `Name` 移动与非 GND 电源旗水平 `Name` 移动（`owner_kind="flag"`，`rotation=0`、`alignMode=3`，杠外留 12 单位实测公式），并在离线用 `native_carrier_problems` 检查标签字盒越出载线段则拒（`DrawPlanError`）。
  - **文字模型框不进布线硬障碍、增量提交不做文字一致性毒化**：`_al_build_field` 不再把 `tboxes`（`value` 框宽已按真实 `value` 宽度，LW5 起不再按 MPN 扩宽）或他网旗名 `row` 框加进障碍 `boxes`（body/keepout/baseline/旗 glyph/异网脚与铜线仍拦）；`_al_commit_segments_tx`、`_al_check_new_segments` 和旗直贴均不再调 `text_consistency_problems()`，避免模型字框切碎通道逼出反向大 U。
  - **投影直连 T 接 + 绕路比约束与防闭环**：接同网既有干线时候选锚点优先排 `_al_projection_targets` 的正交投影点（`tip` 在干线内部的水平/垂直投影，优先与 pin 出脚共线者），从 pin tip 拉直线/L 形线 T 接主干，消除首尾 5 单位小耳朵；铜连接采纳前过 `_al_manhattan_detour_ok`，**单档 `ratio=1.6, slack=40.0`** 且按含两端 stem 的完整脚尖到脚尖路径量距（无 `1.25`/`2.0` 多档阶梯、无 `last_resort` 兜底与假 `detour-last-resort` note，超限或产生新闭环边即回滚换候选锚点）。
  - **终闸 5 类硬 kind，其余 `soft:` 软记录**：`_al_gate_violations_split` 只硬拒 `netlist-partition-mismatch`（`KIND_NETLIST_PARTITION`）、`nc-pin-connected`、`wire-through-body`、`out-of-page`（含标题栏 keep-out）、`user-lock-violated`；`pin-text-press` cap 与 `drawcompiler` 惰性 import 已删。`text-on-wire`/`text-overlap`/`pin-text-press`/`dangling-wire-end`/`collinear-wire-overlap` 等模型洁癖以 `soft: ` 前缀写进 `layout.notes` 与 `result.notes`，`layout.evidence.hard_violations` 只放硬拒项。提案紧凑尺度除上面 30–60/40–80/100–150 外，去耦中心到供电脚尖端目标 35–50、端接距总线 ≤50、TVS 挂母线外侧且 `D1/D2` 间距 ≥80、信号对两端脚序垂直顺序一致（不交叉）。
  - **非拒图几何后处理与防 0 分拒图兜底（LW4–LW6）**：① `_al_finalize_segments_graph` 在 `_al_build_layout` 内做同网原子正交边去重、非锚点度 1 废枝剪枝与非保护度 2 极大共线合并（并查集锚点分区等价或异常即回退该网），`layout.junctions` 在清理后计算（T 接在段端点相连，宿主真实连通以 Protel2 核对为准）；② `_al_place_flag_for_pin` 单档 `glyph_only` 且优先沿引脚 `u_out` 朝外方向挑旗位（只避旗 glyph 重叠/压本体/页框与电源旗字行压本体等物理边界，不查文字间距洁癖、不多遍阶梯）；③ `_al_nudge_text_crossings` 对内部桥接段与「一端固定在引脚/旗锚点、另一端焊在同网铜线」的穿字引线做有界正交平移（穿字严格减少、曼哈顿长 +20 内、UF 等价才采纳，异常整体回滚）；④ `_al_part_conflicts` 已删全部模型 `text_boxes`/`pin_boxes` 冲突（只留本体出页/keepout/本体净距/pin tip 重合或入体物理检查），非锁座位无间隙时退回原提案坐标 + `soft:` note（不再 `unsat_placement`）；⑤ 单次规划 pass（`range(1)`）；铜连接绕路统一单档 `1.6/40` 含两端 stem 量距，超绕或成环即拒该路径并换锚点（责任绘图代理应直接提出走廊通畅的紧凑座位，不靠放宽绕路凑过闸）。另：`netPolicies` 普通标签网可写 `{"policy":"label","labelLength":N}` 指定首选直出桩长（仅优先尝试该长度直出候选，失败仍走原候选兜底，不写则与 `"label"` 一致，可化解相邻竖直脚标签蓝字互叠）；支持 `local-label` 字典 `{"policy":"local-label","groups":[[脚,...],[...]],"exitPins":[脚或null,...]}`（仅信号网，要求各组不重叠且并集恰等于该网全部成员脚；可选 `exitPins` 与 `groups` 等长，元素为对应组内脚 key 或 `null`）：每组内部铜直连并在出口脚挂 1 个标签，跨组靠同名标签连接；指定 `exitPins` 时只用指定脚放沿 `u_out` 纯直线的标签出口桩（直线路径不能压该网任何其它脚尖或既有同网线，且与同网其它标签盒间距 ≥25），未指定时按引脚 `x,y` 字典序自动挑出口脚；组铜只准 T 接前段干线，触碰标签 `tail` 段或末端会在事务内回滚并换走廊重试。
  - **软违规与电气真值去向**：被降级的文字重叠/压线等软项留给落图后的原生 PNG 视觉自审逐岛核对；防漏连/短接以终闸 `netlist-partition-mismatch` 初筛 + 落图后宿主 `Protel2`/网表逐脚核对（关工程重载后）为最终真值。

#### (2) `edit plan --move`（生成带 moveblock 守卫的 ChangePlan）

v1 live 命令（`edit plan --help` 明确：`--work-order` 必须与设计ator 和位移参数一致，否则 bridge 打开前 **exit 5** 具名拒绝）：

```powershell
boardwise edit plan --move --work-order <work-order.json> --designators <REF1,REF2> --dx <与工单一致的5倍数> --dy <与工单一致的5倍数> -o <move-plan.json> --json <move-plan-result.json>
```

- `--move` 原生守卫（`--help` 与总纲 §3.3）：组内必须是普通器件（不能是图框）、`dx/dy` 是 5 的整数倍、目标区域空闲；宿主移动器件**不拖旧线**，所以 `moveblock` 会把组上附着导线拆下重画（内部线平移、边界线正交重画）并规划附件。**电源/地旗（netflag）附着线**：未给 `attachmentDecisions`（裸 `--move`）时，只要旗锚点落在被拆导线的 reported point 上、不直压移动脚且旗网名与导线网名一致（或导线 `Net` 为空由旗名承载），规划器保持旗原封不动（不删不重建、id 不变），并把旗锚点作为显式必经顶点串入重画正交路径；给了 `attachmentDecisions` 时 `netflag` `keep` 同样支持非 far endpoint 的原线 reported point（原地不动 + 路径必经），两点直 stub 仍支持 `move-with-group` 搬迁旗。**仍具名拒绝**：未给附件决策时的 `netlabel` 或认不出的图元（本机 `sch_PrimitiveNetLabel` 不可读，坑 9）、直压移动脚的旗未给 `move-with-group`、旗网名与有名导线网名冲突或旗无网名、`wirePaths` 声明路径绕开原地旗锚点、重画绕障后仍无到达旗锚点的净通路，以及穿组内脚的 T 等不可证形状。
- **必须检查 after-proof 与逐脚后置条件**：读 `edit plan` 产出的计划与 `<plan>.after.json`（或 `--json` 报告），确认 `moveblock` 后置条件、`netlist identity`（移动前后逐脚网络归属不变）、附件去向、受影响边界线重连方案全部成立且没有未解释的 `unknown`/`skipped`。**`route: "agent-adjusted"` 只是来源标签，不是移动正确的证明**（`--help` 原话）。

#### (3) `edit preview` 与 `edit apply`

```powershell
boardwise edit preview <move-plan.json> --json <preview-result.json>
boardwise edit apply <move-plan.json> --json <apply-result.json> --project "<目标工程>"
```

- 参数核对（源码 `cli.py` `_cmd_edit_preview` 与 argparse 实测，修正旧文档「`--file` 一律必填」错话）：两者位置参数都是 `plan`；`--file` 在 argparse 均为**可选**（`[--file FILE]`）。对 live `move-block` 计划：不带 `--file` 时 `edit preview` 走 `_preview_move(plan, None, ...)` 正常预览，`edit apply` 无 `--file` 也可执行（保存后重审项为 `unknown`，需另做网表核对）；**给了 `--file`** 才按 sha256 比对快照，不符返回 **exit 4 stale** 零写入。非 `move-block` / 非 `insert-subcircuit` 的计划在 `edit preview` 不带 `--file` 才 exit 5（帮助字符串里残留的 `--file is required` 字样只对应那一分支）。
- `edit apply` 四重保护（`--help` 原文）：重读页并拒 stale 快照 → 只改目标图元 → 用动作自身回读**加独立几何回读**双验证 → 超时/断连视为 `unknown`，回读页面**绝不重试**；然后 `sch.doc.save` 与重审（无 `--file` 时重审报告为 `unknown`，**绝不称通过**；`--file` 对 `move-block` 快照类型的适用性以实际执行分支为准）。重复运行识别已完成则零写入返回 `exit 0, already_applied`。`--project`/`--instance`/`--port` 用于多窗口路由；`--force` 同样只允许放 WARN 且默认禁用。
- `edit apply` 落完后**还要自己完成持久化闭环**（§6.4：关闭工程从磁盘重载，不能只靠 `edit apply` 内部的 save + review）+ Protel2 逐脚对拍 + `draw lint` + 原生 PNG 视觉。

#### (4) `moveblock` 能力白名单与具名拒绝边界（总纲 §3.3、SKILL §4A）

- **已支持（多数证据为离线 after-proof / fake apply，真机逐项闭环白名单未建全）**：v1 整块平移；带 `netflag` 附着线的局部平移原地保旗 + 旗锚点必经顶点重画（覆盖无 `attachment_ops` 的裸 `--move` 与 `netflag` `keep` 非 far reported point；离线 UF 分区等价、`postcondition_problems` 与 `layout_after_move`/`review_move_after`/`plan_layout_move` after-proof 已证，live/native 闭环待真机验收）；简单直 stub 附件 `keep` / `move-with-group`（限一脚一直 stub 一末端附件简单形状）；700T netflag `delete+place_power` 同形换旗；`wire-attr` 换 id；边界线 `wireRoutes: straight`；远端标签 `move-to` 到 5 网格点（700AB）；v2 单个未镜像普通器件 0/90/180/270 旋转+可选平移（附件仅 `keep` 或窄 `move-to`，需 `moveVersion: 2 + to.rotation`）；显式 `wirePaths` 与 700AF 两种窄锚共享干线；700AL v1 多器件平移下既有 T 唯一重证迁移（700AL 指定复合场景离线/fake apply 已证，live/native 未验收）。
- **明确具名拒绝 / 未闭环**：镜像件旋转、多器件同时旋转、CBB/netflag 旋转；无 wire 直接脚附件；弯 stub 的 `wire-attr` `move-with-group`；无附件决策裸 `--move` 下重画线上的 `netlabel` 或未识别图元；旗直压移动脚却要求 `keep` 留旧点、脱旗或绕开旗锚点的声明路径、网名冲突或无路到达的旗锚点；无法由 after `wireOps` 唯一重证的受影响线既有 junction；任意 T 或跨未受影响线 T。遇到具名拒绝 → 缩小改动到支持形状、改用语义工作单，或按 §5.5 获批窄补缺；**不硬重试、不改引擎**。

#### (5) 文字/属性微调的窄接口

- 只是已有位号/值/网名 ATTR 压线、偏位或需要移出脚轴走廊：用 `PlanAttributeMove`（`change.attribute_moves` 里的行，不是独立 `change.kind='attribute'`）或 bridge `sch.move_attribute`（字段：`owner_kind`、`spec_id`、`wire_index`、`role`、`x`、`y`、`rotation`、`align_mode`、`move_version`（version 2 才动 `value_visible`）、`value_visible`——G02 `d4_attribute_moves` 核对）。它只挪已有 ATTR，**不能新建文字/标签、不能改属性值、不能清空网名**。
- 网名可见性调整遵守「不隐藏读者理解连接所需的名字」（SKILL §5A）：隐藏重复显示名只能用于同段线重复名的显示去重，不能删到一段长线没有名字。

### 5.7 容易误选的入口与明确不存在的能力（防 ③用法踩坑）

1. **`edit` / `ChangePlan` 的 `change.kind` 只有六值**（`src/boardwise/core/changeplan.py:142` `SUPPORTED_KINDS`，G02/G03 实测）：`component-value`（改值）、`add-component`（**只限** `decap-required-caps` 去耦审查修复配方，需 `--report` + `--lcsc` 且 live 规则算落点，落点不由 Agent 给任意坐标）、`patch-pin`（修既有件某脚连接）、`insert-subcircuit`（仅 `rc-lowpass` 和 `divider` 两个窄模板，需显式值与 LCSC）、`move-block`（动旧件）、`draw-module`（由 `draw plan --layout` 或 `draw plan --agent-proposal` 生成；落地走 `draw apply`，`edit preview`/`edit apply` 遇它 exit 5）。**没有**通用 `place-component`、`add-wire`、`place_wire`、`flag` 这类「Agent 指定任意坐标放件/自由拉线」的 `change.kind`——G03 实测向 `ChangePlan.from_jsonable` 传 `kind='place-component'` 或 `'add-wire'` 均抛 `ChangePlanError at changeplan.py:1633`。
2. **`LcedaApplier`（`src/boardwise/engines/lcedaapply.py`）不是公开 CLI**：无公开 CLI verb、不自动选择 session/page，普通子代理在 CLI 层调不到。只收 `draw-module`（拒 `attribute_moves` 与 `value_key`/`valueVisible=False` 写入），保存默认 False，超时/断连为 `unknown` 不重试。两处旧文档更正（G03 §4.1 源码核）：① `WRITE_ACTIONS` 实际有 **6** 个动作，包含 `sch.doc.new`（`:88,98-105`），G02 正文曾漏写它；② 文档（`draw-agent-assets.md:187`、总纲 `:94`）写「只接受空 baseline」已滞后——代码 `:2095-2111` 对空 baseline 直接跳过 census、声明了 baseline 却无 digest 抛 `UNVERIFIED_BASELINE`、非空有 digest baseline 在 `:2113-2141` 做投影比对（自洽设计，属文档滞后不是 ⑦ bug）。
3. **`boardwise lceda` 是只读封闭适配器，不能写原理图**（`boardwise lceda --help` 实测只有 5 个子命令：`status`、`preflight`、`drc`、`netlist`、`render`；不暴露任意 JS `invoke`）：
   - `boardwise lceda status --cli <lceda-pro路径或目录> [--json <out>]`
   - `boardwise lceda preflight --cli <路径> --session <ID> --project <UUID> --page <UUID> --page-type schematic [--json <out>]`
   - `boardwise lceda netlist schematic --cli <路径> --session <ID> --project <UUID> --page <UUID> [--json <out>]`（注意位置子参数 `schematic` 不可省；固定导出 Protel2；`NETLIST_EMPTY` 是失败/不完整不是干净零网；`--json` 父目录必须已存在）
   - `boardwise lceda render schematic --cli <路径> --session <ID> --project <UUID> --page <UUID> --out <新PNG路径> [--json <out>]`（`--out` 父目录须已存在且文件尚不存在，已存在会被拒而不覆盖；底层无参 `getPngFile()`，多页 ZIP 若与全页清单对不上会被拒）
   - `boardwise lceda drc schematic --cli <路径> --session <ID> --project <UUID> --page <UUID> [--json <out>]`（无缓存模式、调 `SCH_Drc.check(true,false,true)`；**exit 0 ≠ clean**，必须读返回的 error 数组与数量；G02 有 exit 0 带 26 warn 前科）
   - 三条铁律：① 父进程先清 `ELECTRON_RUN_AS_NODE`/`LCEDA_RUN_AS_NODE` 并在 Medium 完整性运行（且任务授权、锁内放行，不干扰岳 GUI）；② 它们只读**当前焦点页绝不切页**（`lceda_cli.py:219-270`、`:690-700`），非期望页返回 `TARGET_MISMATCH`——所以多页时必须先由其他受授权动作激活目标页、轮询 `getCurrentDocumentInfo().uuid` 一致并等约 1.2s 再调用；③ `--json` 的父目录先建。
4. **官方原生 `lceda-pro.exe invoke --session <id> --code <任意JS>`**：技术上能调 `eda.*` 写图元，但**绕过 boardwise `ChangePlan`/`moveblock` 守卫**。除任务书/岳专项授权的窄骨架初始化（§5.2 第 2 条）或明确授权只读核查外，A 绘图子代理**不用 `invoke` 写画布**。
5. **绝对禁碰 `sys.set_document_source`**（`risk=dangerous` 侦察工具）与任何 `setDocumentSource` / `getDocumentSource` 灌源码画法：会丢线/合并记录，总纲 §2.2.3 明令禁止。
6. **事实查询补充**：对已有源 `.eprj3` 或页，先按 SKILL §0A 做事实查询（owner 脚、共享网、中间网上的全部脚），规格里每个归属、每条链、每个附件都落回真实存在的件与脚；查不到就补事实或停下问，**不改源网表**。

### 5.8 已知撞墙情形与合法退出（G03 汇总，硬止损不许硬凑）

| 撞墙情形（现象） | 先做什么（排除①–⑤） | 合法退出与后续路径（禁止做法） |
| --- | --- | --- |
| **A. `draw compile` 返回 `ok=false` 或 `recovery.route="agent-adjusted"`** | 读原始拒因（如 V4 `private-middle` 中间网有第三脚、`seriesBranches` 姿态键非法、跨模块铜 700AN、`layout-unsat` 超页框等），回 §3/§4 核对**语义表达与契约**：三脚中点改 `mainPaths.attachments`、有铜两岛合岛、附件归属修正。核对时**不改冻结电气事实** | 若语义与规格写法核对无误后重试仍拒，且**连续两轮无新决定性证据** → **立即停止，具名报「路径 b 在本题首稿落图受阻」**。白纸不能转 `move-propose` 兜底（它要既有 `--evidence` 或 `--layout`，`moveblock` 只动已有图元）！把首轮真实拒图回执 + 最小复现交主代理，由主代理决定是否向岳申请：① 授权在单活页做受控 P-c 原子补缺/对照；② 按 AGENTS §0.3 三步单批报批 **T1 通用活页 `place-component`/`add-wire` 受守卫 `ChangePlan` op**（GAP-10）。**严禁改规格拆功能岛/换岛名/放大页框/调阈值硬凑 `ok=True`，严禁扩充 `drawcompiler`/`placement`/`router`** |
| **B. 任务要求纯离线从零建多页 `.eprj3`**（没有合法容器与页骨架） | 核任务书是否允许在线骨架初始化（在线 `createProject` 或授权 `sch.doc.new`，G08）或是否已有现成 `.eprj3` 可后处理 | 若必须纯离线且无骨架 → 具名报「纯离线容器骨架初始化缺受守卫入口（GAP-09）与离线构件写回器（GAP-12）」。**禁止**手写 `<meta>||<body>|` 序列化造 `.esch2`，禁止拿 `eprj3gen`/`render_esch2_text` 当生成器硬塞 |
| **C. `audit-page` 报告越界或 T 拆网/未过网表核对** | 先确认脚本/分支已含 2026-12-26 离线审计修复（旧版才有负 y 假出界与 JUNCTION 漏并）；查 `--expected-nets` 是否传了（没传 `expectedNetlistChecked=false`）；跨 `lineGroup` 无端点且无 JUNCTION 的内部接触按既有契约不并 | 若对审计口径有疑问，以**宿主重载后的 Protel2 / `sch.netlist` 真实电气网表**逐脚对拍为准，并亲看原生 PNG，绝不因审计提示去乱加标签或改坏线 |
| **D. 跨岛铜或 `mainPath` 跨模块被拒（700AN）** | 回到「两岛之间有没有铜」：这段连接是不是物理功能链的一部分？ | 是 → 合岛（写明合岛三句话）；否 → 若信号改走白名单标签边界（断开实线改两端短桩标签），若电源/地改用旗标。禁止保留跨岛铜又改岛名绕检查 |
| **E. 三脚中点塞进 `seriesBranches` 被 `circuit-invalid` 拒** | 确认中间网确实有第 3 个脚 | 改用 `mainPaths` + `attachments`（`part`/`pin`/`side`），不删第三脚、不放宽 V4 |
| **F. 缺 `SymbolProfile` / 文字未校准 `min_text_gap=0` / 空心 body 非 native art** | 离线先 `from_parsed_symbol` 出脚尖初值定位缺的是不是只有文字锚；查 `profiles` 是否漏 `PWR-*` 旗 profile | 未在授权环境完成真机校准前**禁落图、禁端给用户**，状态写 `blocked` 或「未验收」（缺实测 profile/文字锚），列明需要哪个器件哪个姿态的 `component_pins`/`bboxIds` 实测。禁删字、禁隐藏位号值冒充通过、禁克隆别的 profile 改名冒充 |
| **G. `draw preflight` exit 4（`page-size-unreadable` 或身份/授权不符）** | 查目标工程/页是否对（R1）、sheet `Width`/`Height` 属性是否真能从源记录流读出（坑 49：`getCurrentSchematicPageInfo` 可能给空对象，但 `sys.get_document_source` 记录流里图纸符号有 `Width`/`Height`） | 把原始 preflight 报告交主代理，按受支持方式补齐 sheet 属性后重跑 `preflight`；**禁手填 `--page-box` 绕过、禁默认 A4** |
| **H. `draw apply` 中途 exit 3 / 超时 / `landed:null`（状态 unknown）** | 先只读回读页面（`sch.geometry`/`sch.readback`/`component_pins`）统计已落器件与已画导线前缀 | 按已回读前缀决定续跑或停止；绝不重放整份计划叠件；若无法用受守卫接口续上 → 保留现场与回执报 `blocked` 交主代理，禁止重开空白页悄悄覆盖痕迹 |
| **I. 视觉反复修不好（压字/脚尖折/成对不齐/跨网交叉）** | 先查是不是 01 分岛/归属/成对声明不合理（§6.5 优先级 1），再查工具用法（`textPlacement`/`partTexts`/`labelPolicy` 是否用对） | 在 `moveblock` 支持集内做最小局部 `agent-adjusted` 调整并重跑三关；同一视觉拒因连续两轮无新证据 → 硬止损，保留判废图到证据目录，**不拆岛凑过、不放大页框、不藏文字、不改期望表** |

---

## 6. 自检与看图返工循环（四层 + 三关，缺一关只能写「未验收」）

自检严格按 **(a) 电气意图自核 → (b) 格式与机器闸 → (c) 保存关闭磁盘重载与 Protel2 逐脚核对 → (d) 原生渲染 PNG 逐岛看图自审** 的顺序做。四层各有盲区，**互不替代**；在 `visual-selfcheck.template.md` 与 `drawing-submission.json` 里分栏记录读数。

### 6.1 第 (a) 层：电气意图自核（我画的线是不是我 01 想画的）

- **对拍基准**：开放设计对**自己 01 冻结并登记的期望电气表**（`frozen-intent`）；指定复现题对**源工程/源网表**（`source-netlist`）。画后改期望表迁就图纸 = 判废并追责。
- **自核方式**：
  - 落图前/后可用离线记录解析（针对合法 `.esch2` 页）或宿主 `sch.netlist` / `Protel2` 导出做并查集/成员集合比对（见 §6.2 对离线并查集的注意事项）；
  - 逐项核对：期望网成员集合是否 100% 精确相等、**显式 NC** 是否都有 NC 标记且不在任何多脚网内、**未提及脚**是否保持悬空未被误接进非预期网、是否有脚同时落在多个网（跨多网脚 = 0）、是否有意外多脚自动命名网、业务器件位号集合是否与期望一致（排除图框与非业务符号）。
  - **可见物理连接与实线可追性**（总纲 §4.4-4）：除电气分区外，报告关键功能链（如主功率链、反馈取样链）能否沿图面连续导线追踪，标明哪些段靠同名标签/旗标跳读；防止「画断了再补两个同名标签糊弄成员数」（068Q 变异教训）。

### 6.2 第 (b) 层：格式与机器闸（含已知口径盲区与交叉核对）

#### (1) 官方格式闸 `lceda-pro.exe format validate`

- 参数（G02 `tool_matrix.json` `d1_format_validate` 静态核官方 4.1.123 `app.js` 与 `cli.js`）：`lceda-pro.exe format validate --file <abs_page.esch2> --json`（schema 另有 `lenient`、`noSchema`、`maxProblems` 选项；**SOP 禁止用 `lenient=true` 放宽格式闸**）。它是本地离线格式/结构/跨原子引用/schema 校验，不需要编辑器 session。
- 运行前置（全部满足才跑，见 §2.2）：任务/主代理在 `bridge-real` 锁内明确放行、确认不与岳 GUI 使用冲突；Medium 完整性（`S-1-16-8192`）；安装路径 exe；父进程已清 `ELECTRON_RUN_AS_NODE` 与 `LCEDA_RUN_AS_NODE`；**用 PowerShell `Start-Process` 文件重定向 stdout** 再读 JSON（丙校准 ledger 经验：本机 Python `Popen` 管道会只回 CRLF/超时）：

  ```powershell
  # 仅在任务书授权且主代理锁内明确放行后执行；先 Remove-Item 清两个环境变量
  $exe = "D:\lceda-pro\lceda-pro.exe"  # 以现场实际官方安装路径为准（先只读核实存在）
  $p = Start-Process -FilePath $exe -ArgumentList @('format','validate','--file','<绝对路径.esch2>','--json') -RedirectStandardOutput '<out.json>' -RedirectStandardError '<err.log>' -Wait -PassThru
  $p.ExitCode
  Get-Content -Raw -Encoding UTF8 '<out.json>'
  ```

- 目标判据：`ok=true` 且 `error=0, warning=0`（总纲 §4.4）。
- **已知口径盲区与交叉检查**：
  - **`COMPANION_MISSING` warning**：源 `.esch2` 缺 `CANVAS` 伴随字段时会产生 warning（丙校准 17 页因此 `0E/1W`，徽章完整工程曾达 `0E/0W`）。严格 `0E/0W` 过不了时要如实写 `warning=1 (COMPANION_MISSING)` 并说明是否因宿主离线页缺 `CANVAS`，**不能把 1W 写成 0W，也不能为过 0W 乱塞未核实的 `CANVAS` 数据**；
  - **`REF_UNVERIFIABLE` info**：单文件跨工程引用产生的 info 可接受，但须**单列计数与内容**，不与 error/warning 混报；
  - **G02 本机传输受阻事实**：G02 在干净 env 下 `Popen` 管道得到 `exit 1` 且 stdout 仅 `'\r\n'`，`Start-Process` 三次也在 0.3–0.4s 无输出超时，且伴随岳 GUI 进程退出事件。因此若你在授权锁内仍拿不到 JSON 回执 → 如实记「format validate 本机传输受阻/未通过」，**不连跑 4 次 5 次硬试**，用宿主重载解析、Protel2 导出与原生渲染作旁证但标明官方格式闸未过。

#### (2) 离线 Gate 1：`boardwise draw eprj3 audit-page`

```powershell
boardwise draw eprj3 audit-page <page.esch2> --expected-nets <expected_nets.json> --expected-nc <expected_nc.json> --sheet-attrs <sheet_attrs.json> --json <gate1_report.json>
```

- 参数与格式（`audit-page --help` 实测）：位置参数 `PAGE_ESCH2`；`--expected-nets` 文件内容形如 `{"<NET>": ["<REF>.<PIN>", ...]}`（由冻结 `nets` 导出）；`--expected-nc` 文件内容是脚引用数组（`["<REF>.<PIN>", ...]`）；`--sheet-attrs` 显式图幅属性 JSON（缺省解析页内声明，绝不默认 A4）；`--json` 写 `boardwise.eprj3Gate1Audit/1` 报告（**放在子命令后**）。退出码：`0` = `ok=True` / `1` = `ok=False`（ERROR 级问题）/ `2` = 坏输入或输出拒绝。
- **必核字段**：`summary.expectedNetlistChecked` 必须为 `true`——不传 `--expected-nets` 时 `ok=True` **根本没核网表**！同时核对 `expectedNc` 相关计数与逐脚并查集差异列表。
- **离线 `audit-page` 当前已知口径与交叉核对（2026-12-26 GAP-15/GAP-16 窄批已修复并合入本地 main，先红+2 变异与 67 项聚焦过）**：
  - **GAP-15 已修复（负 y 画布框映射）**：`pageframe` canvas 框现按既有坐标转换映到 record 系后再比较，且兼容既有正 y 合成页；真实负 y 参考页假 `outside-sheet` 实测从 85/19/39/17 降为 0，越界反例仍会报。仍需以重载后的原生 PNG 亲看标题栏与文字遮挡（审计不能替代视觉闸）。
  - **GAP-16 已修复并带明确边界**：现合并**同 `lineGroup`（同 `WIRE`）内端点落在另一段跨度上**以及**显式 `JUNCTION` 点相交各段**；无端点/无 `JUNCTION` 的纯 X 交叉不并，**跨 `lineGroup` 无端点/无 JUNCTION 的内部接触按既有 12 项测试契约仍不并**。宿主合并或拆分线段后若遇跨组 T 报拆网，以**宿主重载 Protel2 / `sch.netlist` 逐脚对拍**为终裁，不乱加标签凑绿。

#### (3) 活页 / 回放 `draw lint`

- 活页（总纲 §4.4 形式，`--help` 核实）：
  `boardwise draw lint --project "<目标工程>" --page <pageUuid> --netlist <captured_sch_netlist.json> --json <lint.json>`。
  `--help` 说明 live lint 只读流程为 `doc.open` + `sch.geometry` + `export.render format=svg`（不写页面内容，但**会移动编辑器标签焦点**，跑完会核对并尝试还原焦点——所以必须在 `bridge-real` 锁内、确认不干扰他人时运行）。
- 离线回放（避免连 daemon）：
  `boardwise draw lint --snapshot <sch.geometry_dump.json> --render <same_page.svg> --bodies <bodies.json> --netlist <netlist.json> --json <lint.json>`（`--snapshot` 配齐 `--render` 时无 daemon 接触）。
  - `--netlist` 接捕获的 `sch.netlist` JSON（形如 `{"type":"EasyEDA","text":"<netlist JSON>"}` 或 EasyEDA 网表本身），供 3 条电学谓词：两端件两脚同网、同一器件电源脚与地脚同网、Ground 旗网络不在网表中。
  - `--render` 是同页 SVG（文字几何 sidecar），不给则文字谓词 `unreadable` 只判线/旗几何；`--bodies` 是每件本体框 JSON（`primitiveId -> [minX,minY,maxX,maxY]`，由 `sch.geometry` `bboxIds` 测量），不给则 L3/L4 本体碰撞半项 `unreadable`。
- **通过标准**：只有 `skipped` **为空数组 `[]`** 才准写 `0E/0W/0I`（或如实报 0E/0W/0I 加无 skipped）。**没传 `--netlist` 时 3 条 L12 谓词静默不跑**；G02 实测回放不带 sidecar 时 exit 0 但 `skipped` 恰 4 项（3 条 L12 + `L11-part-overlap`）。`exit 0` ≠ lint 全跑干净！

#### (4) 原生 DRC

按 §5.7 第 3 条跑 `boardwise lceda drc schematic`（授权、干净 env、已激活焦点页）或宿主 `SCH_Drc.check(true,false,true)`。读实际 error/warn/hint 计数，**exit 0 不当 clean**。注意坑 17（主机 ERC 计数可能是 host-wide）与坑 40（INFO 级 report-only 规则也会挡保存）——报告里区分本页计数与宿主全局计数。

### 6.3 第 (c) 层：保存 → 关闭 → 从磁盘重载 → Protel2 逐脚核对（持久化闭环）

**为什么必须重载**：`draw` 自身的保存/`sch.doc.save` 最高只到 `saved_unverified`（`draw.md:410-417`）；`doc.open` 只是把已打开的文档标签切到前台，**不从磁盘重新加载**；宿主缓存可能让你读到旧内存视图（坑 5 保存异步落盘、坑 13 整关重开后同步滞后视图）。

**持久化十步硬清单**（在 `bridge-real` 锁内单执行者串行做，不与别人抢同一工程）：

1. **封存当前轮前态**：确认本轮产物与 `r00`（或上轮）已快照并写 SHA-256 清单，覆盖磁盘前先做带时间戳的本地备份目录与备份 SHA-256 清单（工程容器放本地 `.tmp_...` 备份目录，**绝不入 git**）。
2. **显式保存**：调 `sch.doc.save`（或落图链内部保存后复查），确认回执 **`saved === true`**（不是只看 HTTP 200 或 ok 字段；`saved:true` 本身仍只表示编辑器接受保存，下一步验证落盘）。
3. **关闭该测试工程（不是只关一个标签或 `doc.open`）**：确认目标测试工程已从宿主关闭；bridge 目录没有通用 close-project 动作（`draw.md:417`），关闭动作须由任务书授权的人机步骤或经授权的宿主 API 完成；**绝不关闭岳的其它工程窗口**。若做不到关闭重开 → 如实记 `saved_unverified` 并写「未验收」。
4. **核磁盘文件**：检查磁盘工程目录/文件修改时间已刷新到本次保存之后；若宿主有未保存缓存提示或磁盘时间未变，停下按 `needs_more_evidence` 报，不拿内存视图硬比。
5. **从磁盘重新打开该工程**：按任务授权的打开方式（宿主打开该精确 `.eprj3` 工程路径或经授权的打开接口）重新加载工程，而不是点切旧 tab。
6. **核对工程与页 uuid**：核对 `dmt_Project.getCurrentProjectInfo().uuid`（或 `doc.list`/`sys.identity`）等于预期 `projectUuid`，目标页 `uuid` 等于预期 `pageUuid`（防打开错工程/错页）。
7. **激活目标页并等就绪**：激活目标原理图页并轮询确认当前文档 `uuid === pageUuid`，**再等约 1.2 秒**（坑 23：目标页自载入后从未激活时 `getExportDocumentFile` 会挂死，约 1.2s 是实测安全间隔）。
8. **导出重载后 `Protel2` 网表**：任选一种经授权通道：
   - 宿主 `eda.sch_ManufactureData.getNetlistFile("<名字>", "Protel2")`（大字符串分多次切片读取 `.text()` 防截断，见 `draw.md:76`/总纲 §4.4）；
   - bridge `sch.netlist`（60s 超时预算；注意格式是编辑器网表类型，若用 EasyEDA JSON 格式则按其 JSON 解析，Protel2 格式以导出回执为准）；
   - `boardwise lceda netlist schematic --cli <...> --session <...> --project <projectUuid> --page <pageUuid> --json <out.json>`（固定 Protel2，只读当前焦点页，H3 第 7 步已激活目标页，父 env 已净化）。
   保存原始导出文件与 SHA-256，**不在解析前手工删改行**。
9. **按本页 Unique ID 过滤 + 重编号映射后逐脚对拍 + 错网负控**：
   - **工程级过滤**（SKILL §5C.5）：宿主网表是工程级，其它页同名网的脚**不算本页 extra**，也不能漏掉本页脚——按本页组件 `Unique ID`（形如 `gge…`，只挂在真实业务器件上）/ 组件映射过滤；区分符号用 `ATTR key="Symbol"`（`partId` 常是共享占位 id 不能当唯一键）。
   - **重编号映射**（SKILL §5C.2 / 总纲 §4.4-2）：保存后宿主可能把 `R1` 重编号成全工程未占用的位号——保存前 100/100 位号一致不算保存后证据！按 `坐标 + rotation + mirror` 建保存前后器件映射，再用组件 **`UniqueId`** 与 Protel2 组件段交叉确认一一对应；把映射表落盘保存。
   - **逐脚判据**：期望网成员集合 100% 精确相等、显式 NC 不在多脚网、未提及脚按 01 合同保持未接、0 脚跨多网、0 意外多脚自动名网、业务位号集合相等。
   - **错网负控（防恒绿对拍脚本，每轮至少 1–2 项，模板默认 2 项）**：① 把期望表某网的一个期望成员改到另一网（或换脚）→ 对拍器必须判 **FAIL**；② 从期望表删去一个期望脚成员 → 对拍器必须判 **FAIL**。记录两份 FAIL 回执，然后恢复未变异冻结期望表（用 SHA-256 校验恢复一致）→ 对拍 **PASS**。负控 FAIL 回执与恢复后 PASS 回执一起进 `drawing-submission.json`（这就是 SKILL §5B「至少一项能否证伪的检查」，防止写个永远返回 True 的恒绿脚本——548K 教训）。
10. **机器闸与原生渲染收口**：在重载后的页面上完成 §6.2 `draw lint`（`skipped=[]`）与 §6.4 `export.render` 原生 PNG 导出并立即记录 SHA。注意宿主重载可能重序列化前缀库文档——**不拿同步后 `.esch2` 字节不变当验收标准**（总纲 §4.4）。

### 6.4 第 (d) 层：原生渲染 PNG 逐岛看图自审（责任子代理必须自己亲看）

- **用对渲染通道**：
  - 首选 bridge `export.render`（底层文档渲染 `getExportDocumentFile`，参数 `params:{"format":"png","pageUuid":"<uuid>"}` 等，按目录回执；多页工程可能返回 zip，按页名/uuid 解出对应页 PNG 核对）；或宿主 `eda.sch_ManufactureData.getExportDocumentFile(...)`；
  - 或在已激活焦点页后用 `boardwise lceda render schematic --cli ... --session ... --project ... --page ... --out <新PNG路径> --json <out.json>`（参数见 §5.7，父 env 干净、Medium 完整性、任务授权）。
- **禁止当验收证据的图**：

  | 图来源 | 它实际是什么 | 为什么不能用 |
  | --- | --- | --- |
  | `getCurrentRenderedAreaImage` / `export.screenshot` 视口截图 | 编辑器视口**缓存帧** | 坑 6 缓存空帧、分辨率/范围不可控、不是完整文档渲染；SKILL §4.4 明禁 |
  | `svgpreview`（离线 LayoutPlan SVG） | 离线 LayoutPlan 诊断预览，body/pin 多为诊断层 | 不等于宿主外观；缺 native art 或文字锚时灰框图连真实符号和字宽都不是（`draw-agent-assets.md:206`） |
  | `render_schematic_svg`（离线 `.esch2` → SVG） | 离线复现图框、单单元符号、导线、接点与可见文字 | 只读不重布线、**不校验电气连通**、不含标题栏表格和精确宿主样式（`docs/draw.md:44`、`draw-agent-assets.md:208`） |
  | `render_symbol_svg`（单符号 SVG） | 单单元符号诊断样式预览 | 配色/线宽/字形是诊断样式，多单元合并视图拒绘，不能冒充 NativeSymbolArt（`draw-agent-assets.md:207`） |
  | 参考工具自带 `render` | 参考工具自己的软件渲染器 | 根本不是立创宿主原生渲染，A 侧本来就禁用参考工具 |

  这些离线/视口图**只能用来辅助排查问题**，在你的记录里必须与原生验收 PNG 分开标类；**拿 `svgpreview`、灰框截图或视口缓存帧勾「视觉通过」= 虚报**。同时注意：即使是原生 `export.render` PNG，也只是「立创画出来的样子」，**原生渲染完成 ≠ 视觉通过**（还要你亲眼看内容）。

- **逐岛四问 + 全项清单（看原生整页 PNG 与必要等比例局部放大图，填 `visual-selfcheck.template.md`）**：
  对每个功能岛逐字回答：
  1. **这是什么功能、归属哪个岛、核心在不在主环？**（看着图能认出是什么电路功能，核心器件在主路径上，没有器件因为摆位困难被扔出它的功能组）；
  2. **怎么连的？和冻结意图/网表对不对得上？**（沿图面铜线追一遍主链与支路，指出哪段靠标签/旗跳读；标签/旗对象属性与网名核对无误；与重载 Protel2 及 `design-intent.json` 的器件、网、NC、未提及脚、隔离域一致）；
  3. **同类/成对支路是否一致？标签/旗是不是贴自己脚？**（同向、对齐、等节距/等桩长、标签阅读方向一致贴自己脚、地旗对称同侧同型、旗 `Name` 没留在旧位置、旗线不从错误方向绕入、独立成对支路没被强行共旗绕合）；
  4. **有没有多余拐点、绕线、跨网穿越、脚尖急折、原副边/隔离穿插？**（S-08 正交、S-09 少拐弯、S-10 不穿体、S-11 交叉趋零、S-22 先直出后弯折、无跨网短接/压字；隔离域两侧与隔离带一眼分清、导线与旗不跨隔离带穿插）。
- **同时对照** `docs/schematic-style-spec.md` 的 **S-01…S-22 与 P7 拒收清单**（重点：S-01 标题栏 0 侵入与下方留白；S-02 岛间空白目标 ≥100、岛内目标 15–30；S-03 核心居中；S-04/S-05 附件贴服务脚/去耦贴供电脚；S-06 同规格成排；S-12/S-14/S-15/S-17/S-18/S-19 标签与无名短网规则；S-16 电源地全旗标不拉母线；S-20 文字水平与合法变体；S-21 不撞不藏、位号与 R/C/L 值永不隐藏）与 SKILL §5A（不连续导线都有可见名字、旗聚簇距离按合法绕行而非欧氏距离）。若旗色或显示像网标让你疑惑（例如蓝色旗名），**不靠颜色猜**：调只读 `sch.geometry` / `.esch2` 查 `Global Net Name` 属性与 `NET ATTR` 区分对象类型。
- **P44 四条（功能关系口径）必须打印/写出**：按 `docs/draw.md:359-383` 与总纲 §4.4 写 P1（宿主脚组与支路关系：支路跟随实际宿主脚侧与脚序、功能对保持一组）、P2（本地旗簇归属：旗簇跟随功能分组归属）、P3（无无故绕行/穿体/跨网穿越/隐藏去向，可见连接清楚）、P4（功能子组关系与同组朝向/端子排/读序一致）。**离宿主脚距离与两维跨度只作诊断读数列出，不设新阈值**（旧 30–65 距离、≥60 跨度阈值已退役；SKILL §5B 括号里还留着旧距离措辞，以 `draw.md` §Baseline 现行口径为准，已在 G04 REPORT 提请 Integrator 同步）。
- **岳 4B 人话四问**：一眼像什么拓扑？高低压能否一眼分辨？核心在主环吗？哪个具体器件/位置最难看、与人类工程师画法差在哪一维？

- **自审判废与重跑规则**：任一岛四问答不上来或任一硬项不过 → **本轮候选判废**（不是「机器全绿先端出去试试」），保留 PNG 与判废理由进证据目录，不端给用户。
  - 你作为责任子代理的自审通过，只能把 `drawing-submission.json` 的 `status` 写为 `submitted` 送 **03/C/D 独立审查 + 主代理亲看**；03/主代理独立验收写 `accepted` 之前，不能写「已验收可用」。

### 6.5 看图发现问题后的修复优先级与返工纪律（SKILL §4、§6，总纲 §3.1）

按固定顺序分诊，**图读不懂先查语义与约束，再查算法**：

1. **先核对意图（01/02-A 层）**：
   - 分岛错误、漏主链、附件归属放错岛、成对支路两侧宿主脚或方向声明不一致 → 先改语义归属与约束（若改电气事实或源理解错误，按规则回 01 重新冻结并记 `intentVersion`；纯画法归属错在 02 记录原因后修正 `PresentationSpec`/`drawing-plan.md` 并重跑该轮验证）。
   - 禁止为绕开编译器位姿/碰撞/布线困难拆散本应同功能组的器件；禁止每次为算法方便重新分岛。
2. **核对工具用法与受守卫局部调整（02-B / C2 层）**：
   - 检查实际传进命令的 `circuit.json`/`presentation.json`/`profiles.json` 和回执，确认参数没传错、选对了通道（别把局部挤压问题拿整页重生成解决）。
   - **优先受守卫局部修改**：整块/单件位姿问题走 §5.6 `move-propose` → `edit plan --move` → `moveblock` after-proof → `edit preview`/`edit apply`（记 `agent-adjusted`）；文字 ATTR 偏位走 `PlanAttributeMove` / `sch.move_attribute`；窄集外漏 NC/漏旗等按 §5.5 获批 P-c 原子补缺并如实记 `bridge-atomic-patch`。
   - **禁止结构性问题的局部化妆**（SKILL §4）：竖排文字、无意义拐线、旗标绕合、成对姿态不一致，先回溯分岛/模块关系/支路约束——不许只旋转文字、拉长/缩短桩、挪单个坐标把根因盖住。
   - **局部化差分约束（总纲 C2 口径）**：局部修改后，**未涉及**器件的位姿、脚尖、导线顶点、文字框差分应为零（或有逐项写明理由的申报）；不冲掉合法手改与用户锁。保存调整前后证据与 `agent-adjusted` 变更记录。
3. **确认引擎/工具缺口（只登记，绝不在画图批顺手修）**：
   - 只有当①已核对意图和工具用法（脚号、脚名、C 号绑定、姿态参数 raw/editor/file 角、profile 真机校准），②用最小输入和真实回执复现现有受守卫接口确实无法表达或错误执行，才判 ⑥真缺操作 或 ⑦实现故障；
   - 画图/双绘任务内**不改 `src/`、不改 `tests/`**；把最小复现与回执写进 `sevenBucketAttribution`（填齐 `excludedAgentBuckets`、`minimalReproCommand`、`receiptPath`、`canBypassFirstDualDraw`），交主代理按 `AGENTS.md` §0.3 / 总纲 §2.3 **三步单独报批**引擎批。

**每轮返工的闭环动作**：修订写入新轮次目录/新轮次号（`r01`、`r02`…，`r00` 首稿封存不动）→ 更新 `drawing-plan.md` 变更说明与 `visual-selfcheck`（新一轮文件，不覆盖旧轮）→ 重跑受影响的电气自核、Protel2 逐脚对拍（含负控）、`draw lint`（`skipped=[]`）与原生 PNG 亲看 → 更新 `drawing-submission.json` 的 `revision`（`revisionOf` 指上轮、`triggerSource` 写清来自自审还是 03/C/D 哪条拒因）→ 交回独立审查（重验 02 + 03）。

---

## 7. 子代理派单与交接合同

### 7.1 主代理派给责任绘图子代理的完整派单模板（六节齐全，直接复制填尖括号）

主代理派单时必须写全六节（`AGENTS.md` 开发运行边界 §4 与总纲 §4.3），并遵守「一张图一个责任子代理」。下面模板只含通用占位符：

```markdown
# 绘图派单任务书：<BATCH_ID>-<DRAWING_ID>（唯一责任绘图子代理）

## ① 前因后果
- 本图任务来源与目标：岳/主代理要求对题面 `<TASK_PROMPT_ID>` 进行 A 侧 boardwise 独立绘制；题面类型为 `<自然语言开放题 / 原理图或工程指定复现>`，共同题面文件 `<题面文件路径>`，SHA-256 `<...>`。
- 若是修订轮：上一轮 `<rNN>` 被 `<03 / C / D / 主代理>` 以以下原始判读/拒因退回（原文摘录，不改写）：`<原始拒因原文与报告路径>`。你是本图唯一责任绘图子代理的同责修订延续（会话 ID `<AGENT_SESSION_ID>`），不是新接手的并行绘图者。
- 已核实的路线依据（必须读原文，附相对路径与行号，勿只信本任务书转述）：
  - `AGENTS.md` §0（尤其 §0.1–§0.5，含「一张图一个责任子代理」现行条目行号 `<现场核实行号>`）；
  - `.agents/skills/boardwise/SKILL.md` §4–§6（R1–R3、bridge 动作与坑表索引）；
  - `.agents/skills/boardwise-draw/SKILL.md` 统一入口节与 §0-pre/§0/§1–§7（现行行号 `<现场核实>`）；
  - `docs/draw-development-process.md` §2.1–§2.4、§3.1–§3.6、§4.1–§4.5（现行行号 `<现场核实>`）；
  - `docs/draw-agent-assets.md` §1–§6、`docs/draw.md` 对应 Preflight / `.eprj3` / move 小节、`docs/schematic-style-spec.md` S-01…S-22；
  - **通用作业手册**：`docs/draw-agent-workflow.md`（本图作业 SOP）及 `docs/draw-agent-templates/` 下 5 个模板。
- 为什么现在做：`<首稿基线 / 某工具路径验证 / 修订闭环原因>`。本任务**零 `src/`/`tests/` 引擎改动**。

## ② 当前树状态与运行环境
- 主仓路径：`E:/boardwise`；本任务工作目录（独立隔离目录或任务 worktree）：`<绝对路径>`；分支 `<分支名>`、`base_sha` `<SHA>`（Swarm 批由 `swarm_task.py claim` 产出并写入 `.boardwise-task.json`）。
- 工作树当前状态：`<干净 / 他人未提交改动清单与归属>`；你不碰他人未提交改动。
- 预算与模型条件：模型 `<型号>`、推理档 `<档>`；步数上限 `<N>`、墙钟上限 `<分钟>`、token/工具预算 `<口径>`；同题 B 侧用相同题面与预算在独立隔离环境另跑。

## ③ 文件域与禁触清单（含信息隔离黑名单）
- **只允许写入**（工作目录内白名单，与所有 active 任务零重叠）：
  - `<你的独立工程/产物根目录，如 E:/boardwise/.tmp_s2/<题号>/a/ 或指定 worktree 内 allowed 路径>`；
  - 跟踪证据目录（若要求随分支保留）：`<docs/verification/<批号>/<子目录>/，仅限非容器报告/JSON/选定原生 PNG>`；
  - 机器白名单（若走 Swarm claim）：`allowed = [<逐项列出具体文件或目录前缀>]`，你只能在这些路径新建/修改文件。
- **禁改文件（碰了会破坏什么）**：
  - `src/**`、`tests/**`、`tests/fixtures/**`：改引擎或夹具会污染 A 侧「用未改工具自主成图」指标，且直接违反 AGENTS §0.3；
  - 共享热文件 `AGENTS.md`、两份 `SKILL.md`、`TASKMAP.md`、`PROGRESS.md`、`handoff.md`、`roadmap.md`、`SCHEDULE.md`、`docs/draw.md`、`docs/draw-agent-assets.md`、`tasks/draw-line.md` 等：由 Integrator 单写，Worker 改会撞单写者规则与其它分支；
  - `.boardwise-task.json`（禁提交进 git）、他人任务 worktree 与未提交改动、历史 `outputs/011e*`/`014_*`/`015b_*`/`016_*` 等禁碰目录。
- **严禁读取/运行（A 侧防污染黑名单，运行后日志会审计）**：
  `D:/dsh/pcbclitool-re/**`、`easyedatool` 任何可执行文件与输出、`.tmp_ref_calib/**`、`docs/verification/ref-calib-1226/**`、`docs/verification/draw-gen-s1/G01/**`、`docs/verification/draw-gen-s1/G03/**`、`evidence/**/reference/**`、B 侧工作目录 `<B_ROOT>`、岳封存的参考原工程（题面未给时）与任何 B 侧中间产物。也不得调用参考工具生成你的底稿、布局、TOML 或网表。

## ④ 交付物与验收
- **必交产物**（全部按 `docs/draw-agent-templates/` 模板填写，不留未解释的 `<...>` 占位）：
  1. `design-intent.json`（对齐总纲 §4.2，冻结后写 SHA-256；`explicit_nc`/`unmentioned`/`knownSliceOutsidePins` 分列，`power`/`ground`/`signalLabelAllowlist`/`forbiddenLabelNets` 与隔离域齐全）；
  2. `symbol-pin-evidence.json`（每件 datasheet 页码/表号、封装变体、脚号/极性、核心人工指定理由、profile 两阶段校准凭据）；
  3. `drawing-plan.md`（分岛三句话、主链读向、成对支路、`mainPaths`/`attachments`、旗/标签三层裁决、契约实测最小样例计划）；
  4. 若进入生产规格/落图：`circuit.json`（真实 `CircuitSpec` schema）、`presentation.json`（真实 `PresentationSpec` schema）、`profiles.json`（真机校准 profile 及测量凭据）；
  5. 每轮 `visual-selfcheck.md`（亲看原生 PNG 逐岛四问 + 机器闸分栏 + P44 四项 + 4B 人话审查）；
  6. `drawing-submission.json`（`status` 只能 `submitted`/`blocked`/`rejected`/`needs_user_decision`/`needs_more_evidence`，含首稿 `r00` 封存 SHA 清单、每轮修订日志、三关分栏读数、未验收项如实声明）；
  7. 本地首稿封存目录 `<r00 目录>`：含 `design-intent.json`、`circuit.json`、`presentation.json`、`profiles.json`、各命令回执、Protel2 导出、lint 报告、原生 PNG 与失败/拒答/超时件原样快照 + `sha256-manifest.json`（容器不入 git）。
- **钉住什么因果判据（三关分开）**：
  - 第 1 关：离线候选 `compile` `ok=true` 且 `readability`/grammar/S-22 显式检查无未解释项；`.eprj3` 页 `format validate` 在获授权执行时目标 `ok=true, error=0, warning=0`（`CANVAS`/`REF_UNVERIFIABLE` 如实单列）；`audit-page` 必传 `--expected-nets` 且 `expectedNetlistChecked=true`（两处已知 ⑦ 用独立核对交叉验证）；`draw lint` 必须 `skipped=[]` 才报 `0E/0W/0I`。
  - 第 2 关：真实写入 → 保存（`saved===true`）→ 关闭工程 → 从磁盘重开 → 核 `projectUuid`/页 uuid → 激活并等 ~1.2s → 重载后 Protel2 按本页 `UniqueId` 过滤、UniqueId+坐标/rotation/mirror 重编号映射后对 `<冻结期望表或源网表>` 100% 逐脚精确匹配（0 错网、0 跨多网、NC/未提及脚合规）。
  - 第 3 关：`export.render`/`getExportDocumentFile` 原生文档渲染 PNG（非缓存截图、非离线灰框 SVG），你自己先逐岛亲看答清四问，再送 03/C/D 独立审查；主代理亲自打开 PNG 复核。缺任一关只能写「未验收」。
- **可证伪要求（指定变异下必须先红，防 548K 空转）**：
  - 对拍脚本/核对逻辑必须通过 **2 项指定变异**先判 FAIL：① 将冻结期望表中某网一个脚成员改到另一网；② 从冻结期望表删去一个脚成员。给出变异输入、FAIL 输出原文与恢复后 PASS 输出原文（恢复用 `cp` 备份并核 SHA-256，禁 `git checkout --`）。
  - 自检断言必须钉在「本图落图后重载读数」与「冻结期望基准」上，**不许把改动前后恒成立的字符串/字段存在性断言冒充逐脚验证**；说明哪些检查在变异下仍应保持绿（如 JSON 语法合法、非变异字段计数不变）并实测区分。

## ⑤ 纪律与红线
1. **一张图一个责任子代理**：你一个人负责本图从 01 到 02 到自纠错全部工作；严禁另派子代理画电源/MCU/接口子模块拼岛，严禁请求主代理代画或代改坐标冒充自主。03/C/D 只审不画；返工只在你本人同责会话另存 `rNN` 进行。
2. **真机/bridge 硬闸**：仅当任务书点名精确目标工程 `<逐字工程名>` 且任务 manifest `allow_bridge=true` 时才可执行 live 步骤；所有真机/bridge 写与宿主导出只走 `swarm_task.py lock-run --name bridge-real` 全局串行锁；先核 `BOARDWISE_WRITE_PROJECTS` daemon 启动白名单；严格执行 R1–R3（`doc.list` 工程名逐字一致、`sys.identity`、写带 `pageUuid`）。禁地 `毕设FOC驱动板`、`CH340G.eprj2`、`ROBOT ctrl FOC.eprj2` 及一切真实工程永不写；`test`/`test2` 未点名禁用；不碰岳正在用的立创窗口，不 `taskkill`/重启 GUI。未获上述授权时只做离线候选并写「未真机落图/未验收」。
3. **官方 `lceda-pro.exe` 限制**：未经主代理在锁内明确放行，绝不运行 `lceda-pro.exe`；获准运行时先在父 shell 清 `ELECTRON_RUN_AS_NODE`/`LCEDA_RUN_AS_NODE`、用 Medium 完整性与官方安装路径、记录运行前后立创 PID 基线。禁 `sys.set_document_source`、禁原生 `invoke` 任意 JS 绕过守卫写画布（专项授权骨架初始化除外且须记账）。
4. **路线与引擎零改动**：不硬凑 `draw compile`（拒图/`agent-adjusted` 回收提示按 `docs/draw-agent-workflow.md` §5.8 路由）；不对白纸跑 `move-propose`；不手搓 `<meta>||<body>|` 序列化、不写一次性布线器/手摆全图坐标生成器；不改 `src/`/`tests/`，引擎缺口只登记最小复现交主代理按 §0.3 三步报批。
5. **git / 删除 / 测试纪律**：只在任务 worktree 非 `main` 分支按 `.boardwise-task.json` 白名单逐个 `git add <具体文件>` 小批 commit（禁 `git add -A`/`git add .`、禁空提交、禁提交 `.boardwise-task.json`、禁 `--no-verify`）；禁 merge `main`、禁 push；禁 `git checkout --`/`git restore`/`reset --hard`/`clean`/`stash`；任何删除只走 Windows 回收站 API，禁 `rm`/`rm -rf`/`unlink`；工程容器与派生副本不入 git（R4）；公司板公开产物只用 `PCB1` 类匿名代号（R4b）。测试只用 `swarm_task.py run-tests` 跑 `allow_levels` 内 L0/L1 点名测试，禁全量、禁 `-n auto`、禁 `--dist load`。
6. **真机授权参数原样核对**：引用任何 CLI 参数前先跑 `boardwise ... --help`（离线只读、设 `BOARDWISE_NO_AUTO_DAEMON=1`）核实；禁止凭本任务书二手转述背参数。

## ⑥ 预算与交卷格式
- **预算与停止线**：最多 `<40>` 模型步骤或 `<30>` 分钟（先到先停；以任务书点名为准）。同一目标/同一拒因**连续两轮无新决定性证据立即硬止损**，不得「再试最后一个参数」续跑，不得加派子代理或开新 worktree 掩盖路线错误。
- **交卷必须给实测读数原文**（命令 → 汇总行/关键字段原文 → 差异与变异结果），不许只写「测试通过/画好了」：
  - 01 冻结：`design-intent.json` 与 `symbol-pin-evidence.json` 的 SHA-256；`needs_user_decision` 状态；
  - 路径选择与 profile：选了哪条路径及理由、profile 校准状态与实测页 uuid/探针证据；
  - 四层自验读数：电气意图对拍计数；`format validate`/`audit-page`/`compile`（含 `delivery`）/`draw lint`（含 `skipped` 原文）读数；重载后 Protel2 逐脚匹配数/总数与 UniqueId 映射文件路径；2 项错网负控「先 FAIL 后 PASS」原文；原生 PNG 路径与 SHA-256、逐岛四问结论摘要；
  - 首稿封存：`r00` 目录、清单文件路径与 SHA-256、包含的失败候选数；后续修订轮次列表与每轮拒因/改动摘要；
  - 预算用量：`steps`/`wallSeconds`/`toolCalls`/`usage`（平台给则附 input/output/cacheRead/cacheWrite）；
  - 交接状态：`submitted`（或受阻/待决状态）、未验收项与剩余风险清单、下一步最小建议动作；Swarm Worker 另须提交本任务白名单内代码/文档并 `closeout` 返回 `ok=true`（若有 Swarm 集成任务要求）。交卷正文结论控制在任务书规定字数内（默认 ≤2000 字，主代理另有规定从其规定），详细日志落文件给路径。
```

### 7.2 标准目录与交接产物清单（总纲 §4.1 对齐）

主代理与责任子代理按以下结构组织本图证据（跨阶段需随 git 分支保留的非容器验收证据放跟踪的 `docs/verification/<批号>/` 下对应子目录；原始工程容器 `.eprj3`/`.esch2`/`.epro2` 与大体量缓存只放本地 `.tmp_<批号>/` 或任务工作目录，在报告与提交 JSON 中用**行内代码路径**引用，不写 Markdown 死链、不 commit）：

```text
<本图交接根目录（跟踪证据目录或本地工作根）>/
  baseline/manifest.json         # 输入题面/源路径与 SHA-256、工程/页 UUID、git base_sha、工具与宿主版本
  design/design-intent.json      # 由 design-intent.template.json 填写并冻结
  design/symbol-pin-evidence.json# 由 symbol-pin-evidence.template.json 填写（随 01 一并冻结）
  decisions/ledger.md            # FACT / USER / DECISION / INFERENCE / ASSUMPTION / UNKNOWN / REJECTED 分栏
  stages/01-planning/            # TASK.md、submission.json（含冻结文件 SHA-256）、REPORT.md、acceptance.json（03 写）
  stages/02-execution/           # TASK.md、drawing-plan.md、drawing-submission.json、REPORT.md、acceptance.json（03 写）
  stages/03-review/              # 只由 03 审查子代理写：TASK.md、visual-first-notes.md（看图先行原始记录与 SHA）、claims_for_falsification.json、submission.json、acceptance.json、ACCEPTANCE.md
  renders/                       # 选用的原生 PNG（整页与关键局部，可跟踪 PNG 格式；非原生预览另标目录与性质）
  metrics/                       # 位号/UniqueId 重编号映射、逐脚对拍、负控回执、lint/format-validate 报告等 JSON
  <本地封存根>/r00/              # 首稿与失败/超时件原样目录快照（本地保存，含 sha256-manifest.json，封存后只读）
  <本地封存根>/r01/ ...          # 后续同责修订轮次目录（永不覆盖 r00）
```

**责任子代理交卷前逐项打勾清单**（少一项就如实写未做，不默勾）：
- [ ] `agentSessionId` 与派单一致；本图没有拆给其它子代理画模块、没有主代理代画、没有读禁读黑名单路径（已在 `responsibleAgentAttestation` 声明）。
- [ ] `design-intent.json` 与 `symbol-pin-evidence.json` 字段无残留未解释的 `<...>` 占位，`needs_user_decision.triggered` 与当前状态一致；若触发待决已停止落图。
- [ ] `symbol-pin-evidence.json` 中每个落地器件的脚都有脚号/极性 datasheet 或符号 PIN 出处；没有未核实的极性（K/A、光耦两侧、MOS G/D/S 体二极管、变压器同名端等）混进落图。
- [ ] 所有 `allowedForLiveLanding=true` 的 profile 都是 `host-measured` 且覆盖实际使用姿态、文字锚与 native art 已核；没有任何 fixture/别的器件 profile 改名替身落真机。
- [ ] 所有提到的 CLI 参数都经现场 `--help` 或任务提供的参数核实表验证；`--expected-nets`/`--expected-nc` 由冻结表导出，未画后改期望表。
- [ ] 若未获真机授权：没有连 daemon、没有跑 `lceda-pro.exe`，所有 gate 状态如实标 `not-run-unauthorized`/`unverified`，`threeGatesAllPass` 为 `false` 或 `null`，并明确写「离线候选/未验收」。
- [ ] 若已做真机落图：完成持久化十步（特别核实**真关闭工程从磁盘重开**，不是 `doc.open`），重载 Protel2 按本页 Unique ID 过滤 + `UniqueId` 重编号映射对拍 100% 相等，2 项错网负控先 FAIL 后 PASS 回执齐全，`draw lint` `skipped=[]`，`export.render` 原生 PNG 已亲看且每岛四问答案写在 `visual-selfcheck`。
- [ ] 首稿 `r00`（含失败/拒答/超时件）在送审前已生成目录快照与 SHA-256 清单；本轮若是返工，已写新轮次 `rNN` 与 `revisionOf`，旧轮次文件未改。
- [ ] `status` 写的是执行者允许的状态（未自签 `accepted`），`ledgerMetricsSnapshot` 中 `humanAuthoredFirstDraft` 为 `false`、`interventions.count` 如实填写（0 也显式写 0）、`toolChangesDuringRun` 为 `[]`（若评测期真改了工具则列 commit SHA 与文件并如实说明，不能混充纯现有工具首稿）。

### 7.3 `drawing-submission.json` 字段导读与审查交接

`drawing-submission.template.json` 已按上述合同组织，责任子代理只需替换占位值；主代理和 03/C/D 按以下主干索引核对（字段名与模板一一对应）：

| 字段块 | 关键字段与要求 |
| --- | --- |
| 顶层身份与状态 | `schema`（`boardwise.drawingSubmission/1`）、`taskId`/`batchId`/`drawingId`、`side: "A"`、`status`（六种状态中的执行者五种，见模板 `statusEnumAllowedForExecutor`）、`agentSessionId`、`responsibleAgentAttestation`（单责任主体/未代画/未用参考工具的声明与禁读核对清单） |
| 轮次修订链 | `revision`：`round`、`revisionOf`、`previousRoundSubmissionSha256`、`triggerSource`（`first-draft`/`self-visual-check`/`03-review`/`C-review`/`D-review`/`lead-verification`）、`reviewFindingRefs`、`changeSummary` |
| 模型与预算 | `modelAndBudget`：`model`/`reasoningEffort`/`budgetLimits`/`actualUsage`（含 `steps`/`wallSeconds`/`toolCalls`/`tokens` 与分阶段耗时） |
| 冻结输入 | `frozenInputs`：`designIntentSha256`、`symbolPinEvidenceSha256`、`drawingPlanSha256`、`circuitSpecSha256`/`presentationSpecSha256`、`frozenExpectedNetsJsonPath`/`Sha256`、`expectedBenchmarkKind`（`frozen-intent` 或 `source-netlist`）、`frozenTableUnchangedAfterDrawing` |
| 目标与授权 | `targetAndIdentity`：工程/页 `projectUuid`/`pageUuid`、`pageBoxMeasured`、`preflightReportPath` 与 `authorization`（逐字点名、`allow_bridge`、`bridge-real` 锁、白名单、R1–R3、写带 `pageUuid`、未干扰人工 GUI、纯离线标记） |
| 路径与 profile | `routeAndTooling`：`primaryRoute`（枚举见模板）、`routeDecisionReason`（按输入条件非背题）、`symbolProfilesSummary`（落真机 profile 全实测与文字锚确认）、`automaticDraftAttempts`（`compile` 的 `exitCode`/`ok`/`deliveryStatus`/`recoveryRoute` 与回执路径）、`localRefinements`（区分 `agent-adjusted` 与 `bridge-atomic-patch` 账）、`contractMeasuredBeforeBatch`（最小样例与 `component_pins`/`getAllPins` 实测凭据） |
| 首稿封存 | `firstDraftSeal`：`sealDirectoryLocalPath`、`manifestFilePath`/`manifestFileSha256`、`sealedBeforeIndependentReview: true`、`includesFailureAndTimeoutArtifacts: true`、`files[]`（相对路径 + `sha256` + 类别）。封存是**目录快照 + SHA 清单**，首稿此后只读 |
| 四层自验 | `fourLayerVerification` 下 `layerA_electricalIntentSelfCheck`、`layerB_formatAndMachineGates`（`officialFormatValidate`/`eprj3AuditPage`/`compileOrPreflightGates`/`drawLint`/`nativeDrc`/`p44FunctionalFourItems`）、`layerC_persistenceAndProtel2Reload`（`saveReturnedSavedTrue` → `reopenedFromDisk` → uuid 核对 → 激活与 1.2s → Protel2 导出与哈希 → `UniqueId` 映射 → 逐脚计数 → 2 项 `negativeControls` 先 FAIL 后 PASS → `persistenceStatus`）、`layerD_nativeVisualSelfCheck`（自审表路径/SHA、原生渲染通道与 PNG 路径/SHA、禁用预览替代声明、遗留视觉拒因列表） |
| 三关汇总 | `gateSummary`：`gate1SelfAuditAndMachineGates`/`gate2PinConnectivityAndPersistence`/`gate3NativeVisual` 各给 `pass`/`fail`/`not-run-unauthorized`/`unverified`；`threeGatesAllPassClaimedBySubmitter` 只是自报汇总，永不替代 03 `accepted` |
| 台账快照与归因 | `ledgerMetricsSnapshot`（字段名对齐 G05 台账：`firstDraftComplete`、`threeGatesAllPass`、`humanAuthoredFirstDraft`、`requirementsCoverage{satisfied,equivalent,missing,wrong}`、`pinExactMatch`/`pinDeclaredTotal`/`wrongNetPins`/`multiNetPins`/`explicitNcViolations`/`unmentionedMixedCount`、`pinBenchmark`、`interventions{count,items}`、`agentVisualIterations`、`toolChangesDuringRun`）；`sevenBucketAttribution[]`（`primaryBucket` 七选一、⑥/⑦ 必填 `excludedAgentBuckets`/`minimalReproCommand`/`receiptPath`/`canBypassFirstDualDraw`）；`unverifiedItemsAndRisks`；`stopLossHandoff` |
| 审查交接 | `reviewHandoff03CD`：中立源输入、封存产物输入、规则文件路径与**可独立复算/证伪的命令列表**（不含诱导性推理说明） |

**03 / C / D 怎么接你的提交（写进派单让责任子代理配合，不阻拦盲审）**：
- 03 验收者：只拿中立源事实/冻结意图（或源网表）、你的封存产物与原生渲染路径、规则文件路径和可复算命令；**先看产物从零复算，再打开你的 `drawing-submission.json`/REPORT 对账**；至少做 1–2 项错网变异验证你的对拍会判 FAIL，推翻不了才写「复算一致」。
- C 审查者：只拿共同中立题面、你的冻结意图（主代理可隐去自辩推理段）与重载后 Protel2/器件 Value/封装清单，独立判需求条目 `满足 / 等价满足 / 漏项 / 做错`、等价选型 datasheet 依据、脚功能/极性/上拉/续流/终端/绕组接法、显式 NC vs 未提及脚、隔离域地网是否短接与电源地旗策略。
- D 审查者：只拿 `docs/schematic-style-spec.md`（S-01…S-22、P7 拒收清单）与原生渲染 PNG（建议主代理先把文件改名 `board_1.png`/`board_2.png` 隐去 A/B 与工具品牌，映射表由主代理保管到 D 判读封存后再揭晓）；D **先盲写逐岛四问判读并记 SHA 落盘**，再给视觉通过/拒因，不看你的设计说明猜意图。若 D 对旗色/网标外观有疑问，允许调只读属性核对 `Global Net Name` 与 `NET ATTR` 对象类型，不靠颜色猜。
- C、D 各自先独立封存结论，之后才互看、与你的报告对账及与岳封存的原工程对照（开放自造题无外部原件时「原工程」栏写 `N/A（自造开放题无外部原件）`，以「01 冻结意图 + 开放题等价判据」作共同锚）。

---

## 8. 反过拟合红线与连续两轮硬止损

### 8.1 本 SOP 与责任子代理都禁止的写法（背题与特判零容忍）

以下做法一经发现，相关产物判废、不计入「首次独立成图」分子（严重污染时该题后续只能归回归集）：

1. **按位号、型号或特定网名写特判**：例如在脚本/规格/提示词里写「如果是某个具体芯片型号就把脚 X 连到 Y」「如果网名等于某题特定名就摆到坐标 (x,y)」；流程代码只能按**通用电气角色**（`power`/`gnd`/`signal`、`core`/`owner` 归属、白名单）与通用契约工作，不能按具体答案位号/型号硬编码布局分支。
2. **给某类电路写死像素/单位坐标表**：例如为某类拓扑预置一张 `{"core": (100, 200), "left_branch": (50, 200), ...}` 固定坐标表、或在 SOP/提示词里给出某题可直接抄的每个器件落点 `(x,y)` 清单。通用 SOP 只写**相对阅读方向、对齐/节距目标、间距参考范围与实测契约**，具体座位由本题功能语义与合法受守卫落图通道决定。
3. **把某道测试题的答案拓扑写成默认必选模板**：例如把某道题的特定外围组合、特定脚序定义、特定分压比或特定绕组接法写成「凡遇到此类题都默认这么画」的内嵌答案 JSON。模板里只允许出现字段结构、枚举说明与 `<...>` 通用占位。
4. **把开发题/校准题的具体答案写进提示词或 SKILL/SOP 当例子让子代理背**：尤其不得把自造开发题里的具体针脚编号定义、具体地址脚接法等写进本手册当「示例模板」（开发题可以在 STAGE2 阶段作为测试题面存在，但其答案细节绝不进入 G04 通用 SOP）。
5. **为过闸藏文字、放宽规则或改判据**：隐藏位号或 R/C/L 值（违 S-21）、把竖排字旋转藏丑（违 S-20/§4）、放大页框 `--page-box` 或改标题栏 keepout 凑过（SKILL §0A.1 禁放大页框）、放宽 V4 `seriesBranches` 规则或改阈值凑编译 `ok=True`、把 `draw lint` 非空 `skipped` 当干净、把 `exit 0` 当 DRC 干净。
6. **为了 ERC 好看篡改脚状态**：把题面/源未提及脚接电源地、或给未提及脚乱打 NC 叉以消悬空警告；把显式 NC 与未提及脚合并成一栏。
7. **拿参考答案或 B 侧产物冒充 A 的自主设计**：让 `easyedatool` 出 TOML/底稿/布局再搬进 boardwise；读取 B 侧工程/网表后照抄网络或坐标；把岳封存的参考原工程网表当开放题期望表；把 G01/G03/`ref-calib-1226` 里的参考细节摘进提示词喂 A。
8. **拿「编译器泛化」冒充「Agent 泛化」**：靠改 `drawcompiler`/`placement`/`router`/`pagecompiler`/`jointcompile` 让某题变绿后宣称流程泛化；或者把只在原失败题调参调绿的产物称为「泛化能力已证」（总纲 §3.6：流程/知识/工具调整后须**换未见过的新盲测题**验证；看过的题立即转回归集）。

**可以吸收参考方法什么（边界说明）**：只吸收通用方法论原则——例如「窄而明确的确定性表达优于无边界全局搜索」「硬拉铜线会导致穿体/压字/绕行时，优先修语义座位或采用合法标签/旗边界而不是乱绕」「未启用/未验证的检查明示，不拿 0 或 exit 0 冒充绿」。这些原则已经写进本手册并用 boardwise 自己的规格与红线表达；**不搬参考工具的 TOML 语法、格式字段或私有命令给 A 用**。

### 8.2 连续两轮无新决定性证据：硬止损规则（必须执行，不许「再试最后一个参数」）

- **计数口径**：对同一个明确目标（如同一布局/连通子目标）或同一个拒因（相同的错误码 + 相同根因描述），每做一次正式尝试算一轮。第 1 轮失败后可以基于诊断做第 2 轮修正尝试；**第 2 轮仍未过、且与第 1 轮相比没有新的决定性证据时，立即停止所有同路线重试**（AGENTS §0.5、`boardwise-draw` SKILL §5B、总纲 §4.1）。
- **什么才算「新的决定性证据」**（三者有其一，且改变了对根因的判断或提供了新事实）：
  1. 通过最小复现/独立工具**第一次实测到此前不知道的客观读数**（例如实读了某个姿态下 `component_pins` 真实脚尖坐标/文字框，证明原先脚位/旋转方向契约写反了；或离线解析证明某网确实接了第三个脚）；
  2. 原始回执给出了**此前没出现的具名拒因**（不是同一拒因换了行号/参数名重现），指向一个新的可验证原因；
  3. 审查者/主代理提供了**新的中立事实或源澄清**（如设计者回答了 `needs_user_decision` 问题）。
- **什么不算新证据**：只把 `--page-box` 放大几格、把某个间距参数改个数字再试一次、换个随机种子/候选序号重跑、把报错规格删两个字段绕闸、新开一个 worktree 或加派一个子代理从零再碰运气、隔几分钟把同一条命令再发一遍。

### 8.3 硬止损时必须交回的信息（停止交接也是交付）

触发硬止损、预算到线或授权/前置缺失停止时，责任子代理立刻停止落图动作（保持现场可回读、不擅自删除证据），在 `drawing-submission.json`（`status` 写 `blocked` 或 `needs_user_decision`/`needs_more_evidence` 按实情）与简短 `REPORT.md` 中交回以下全部内容：

1. **当前身份与状态**：`agentSessionId`、当前轮次 `rNN`、`design-intent.json` 与当前规格的 SHA-256、目标工程名/`projectUuid`/`pageUuid`（若做过真机写，当前页面回读到的已落图元计数与最后已知干净状态——现场是否有未确认半成品必须写清）。
2. **原始拒因与命令原文**：最近两轮每条失败命令的完整参数与原始回执/错误文本（未删减关键行）、退出码（含 `exit 3 unknown` 时回读到了什么）。
3. **已验证的客观读数**：实测 pin 坐标/朝向/profile 校准状态、已通过的逐脚计数与未通过脚列表、`audit-page`/`lint`（含 `skipped`）/`compile`（含 `delivery`）读数、已看过的原生 PNG 路径（若有）与判废点。
4. **已排除的①–⑤原因与侦察结论**（SKILL §5B「先侦察再实现」）：写明你排除了哪些 Agent 侧原因（①需求、②知识、③用法、④反馈、⑤流程）及排除依据；若怀疑工具缺口，给出**哪一行代码/合同决定**、三种最小改动设想及各自预测读数（只写侦察报告，**不改代码**）。
5. **首稿与失败封存位置**：`r00` 与本轮失败候选封存目录本地路径、`sha256-manifest.json` 路径与清单 SHA-256（失败件不删、不覆盖）。
6. **七桶初判与是否可绕开**：`primaryBucket`（①–⑦）+ `evidencePath`；若初判 ⑥/⑦，附 `excludedAgentBuckets`、`minimalReproCommand`、`receiptPath`、`canBypassFirstDualDraw`（首轮双绘能否绕过，例如 GAP-12 离线写页缺口可被路径 b 绕开）。
7. **现行 SOP 指向的备选主链/最小下一步建议**：
   - 若卡在线 b `compile` 拒图且非语义错 → 建议主代理二选一：向岳申请在授权单活页做受控 P-c 原子补缺/对照实验，或拿现有最小复现按 `AGENTS.md` §0.3 三步单批报批 **T1（通用活页 `place-component`/`add-wire` 受守卫 `ChangePlan` op）**；
   - 若卡在纯离线容器/构件（GAP-09/12） → 建议改走已授权在线骨架初始化（G08）+ P-b 活页落图，或把离线后处理范围收窄到已有页；
   - 若卡在缺实测 profile/文字锚 → 请求主代理提供一次锁内契约实测窗口或补测清单，未补前保持离线候选不冒称落图；
   - 若卡在关键需求歧义 → 列出 `needs_user_decision` 的 1–5 个关键问题与可选方案请岳/设计者拍板。

**停止后的现场清理**：清理自己起的探针子进程/后台 pytest（用回收站规则清理临时文件或不清理留待审计，绝不 `rm -rf`）；若是共享 bridge daemon 不擅自杀；若 daemon 确为本批拉起，按任务书纪律关停并核对未被自动重拉；最后核对一次 `bridge status`/`Get-Process` 只读状态并写入交接报告。

---

## 附录 A：经现场 `--help` 核实的 CLI 参数速查（防止写错命令）

下表每条都在本任务 worktree 现场执行 `python -m boardwise.cli <子命令> --help` 验证（环境 `BOARDWISE_NO_AUTO_DAEMON=1`，清除了 `ELECTRON_RUN_AS_NODE`/`LCEDA_RUN_AS_NODE`），全部退出码 0；完整 stdout 保存在跟踪证据文件 `docs/verification/draw-gen-s1/G04/cli_help_receipts.json`。注意 `--json` 在各子命令上的位置：**`boardwise` 顶层与 `boardwise draw` 父命令没有全局 `--json`**，必须把 `--json <path>` 放在具体子命令之后。

| 命令（子命令路径） | 位置参数 | 本手册用到的已核实选项（以 `--help` 为准，不在此表出现的参数不要瞎编） | 已核实退出码/关键判据出处 |
| --- | --- | --- | --- |
| `boardwise draw preflight` | 无 | `--page`、`--project`、`--instance`、`--port`、`--layout`、`--new-page`、`--keep-names`、`--json` | `--help` + `docs/draw.md:57-61`：`0` 通过 / `2` 环境输入不可读 / `4` 图幅不可读或身份授权拒；`ok=true` + `boardwise.draw-preflight/1` + 实测 `pageBox` |
| `boardwise draw compile` | 无 | `--circuit`（必）、`--presentation`（必）、`--profiles`（必）、`--preflight`、`--page-box`、`--out`（目录）、`--json`（文件）、`--intent` | G02/G03 实测：父目录预建后 `0`（但 `delivery.ok=false, status=unverified`），`--json` 父目录未建 `5` |
| `boardwise draw plan` | 无 | `--circuit`（必）、`--presentation`（必）、`--profiles`（必）、`--candidate`、`--layout`（PageLayoutPlan）、`--lcsc`、`--value`、`--page-box`、`--preflight`、`--keep-names`、`--page`、`-o`/`--out`（ChangePlan 文件）、`--json`、`--intent`、`--project`、`--instance`、`--port` | `--help`；`--preflight` 绑定 live 页时重读图幅 |
| `boardwise draw apply` | `plan`（ChangePlan JSON 路径） | `--page`、`--new-page`、`--page-name`、`--expect-census`、`--circuit`、`--presentation`、`--profiles`、`--layout`、`--keep-names`、`--render`、`--out`、`--json`、`--force`、`--page-box`、`--project`、`--instance`、`--port` | `--help`：`0` applied/`already_applied`、`2` 效果不在、`3` unknown/回读不符、`4` 守卫拒、`5` 计划不可用；`--new-page` 与 `--page` 同给 `5` |
| `boardwise draw move-propose` | 无 | `--evidence` 或 `--layout`（二选一必填组）、`--circuit`、`--profiles`、`--page-box`、`--designators`（必）、`--dx`（必）、`--dy`（必）、`--reason`（必）、`--presentation`、`--strategy {direct-move,recompile-with-locks}`、`-o` | `--help`；只验证位号/网格步长/理由，目标占用与网表同一性留 `edit plan` 判定 |
| `boardwise edit plan` | 无 | `--move`、`--work-order`、`--designators`、`--dx`、`--dy`、`--layout`、`--circuit`、`--presentation`、`--profiles`、`--page-box`、`-o`/`--out`、`--json`、`--file`、`--rule`、`--designator`、`--pin`、`--lcsc`、`--report`、`--insert`、`--net`、`--r`、`--r-lcsc`、`--c`、`--c-lcsc`、`--r1`、`--r1-lcsc`、`--r2`、`--r2-lcsc`、`--project`、`--instance`、`--port` 等（本手册仅推荐 `--move` 局部链；`--insert` 限 `rc-lowpass`/`divider`） | `--help`：坏/不一致工作单在 bridge 前 `exit 5`（G03 V2 实测 `--move --work-order <bad.json> --designators ... --dx ... --dy ...` exit 5） |
| `boardwise edit preview` | `plan` | `--file`（帮助声明必填快照核对）、`--json`、`--view {schematic,pcb}`、`--project`、`--instance`、`--port` | `--help`：stale/目标移动 `exit 4`，永不写画布 |
| `boardwise edit apply` | `plan` | `--file`、`--json`、`--force`、`--view {schematic,pcb}`、`--port`、`--project`、`--instance` | `--help`：`already_applied` 重跑 `exit 0`；超时 `unknown` 不重试；无 `--file` 重审为 `unknown` |
| `boardwise draw lint` | 无 | `--page`、`--snapshot`、`--render`、`--bodies`、`--netlist`、`--json`、`--project`、`--instance`、`--port` | `--help` + G02 实测：缺 `--netlist` 跳过 3 条 L12；回放缺 sidecar 可 `exit 0` 但 `skipped` 4 项；网表不可读 `exit 2`；必须 `skipped=[]` |
| `boardwise draw eprj3` 子命令 | `audit-page`/`grid-audit`/`sync-flags`/`snap-grid` 各接 `<page.esch2>` 位置参数 | `audit-page`: `--expected-nets`、`--expected-nc`、`--sheet-attrs`、`--json`；`sync-flags`/`snap-grid`: `--out`（新文件，禁原地）、`--json`；`grid-audit`: `--json` | `--help` + G02 实测：`audit-page` `0/1/2`；`sync-flags` 原地覆盖 `2`；`grid-audit` 有 offgrid `1`；`snap-grid` `0`；**没有** `ensure-lib`/`place-labels` CLI（在模块层） |
| `boardwise draw explain` | `FILE`（`.epro2` 或 `.eprj3` 文件夹，只读） | `--summary`、`--net`、`--part`、`--from`、`--to`、`--source-id`、`--from-source-id`、`--to-source-id`、`--board`（`--summary`/`--net`/`--part`/`--from` 四选一互斥） | `--help`：`0` 已回答 / `2` 参数或查询名被拒（歧义具名拒）/ `3` 模型无器件 |
| `boardwise draw v4-facts` | 无 | `--file`（必，`.eprj3`）、`--board`、`--profiles`、`-o`/`--out`、`--circuit`（须配 `--out-circuit`）、`--out-circuit`、`--out-evidence`、`--out-presentation`、`--out-profiles`（须配 `--profiles`） | `--help`；`--out-profiles` 只补实例姿态证据不重测文字 |
| `boardwise draw propose` | 无 | `--intent`（必，DesignIntent 合同）、`--circuit`、`-o`/`--out`、`--json` | `--help`；产出 PresentationSpec 草稿，输入不是本手册流程模板 |
| `boardwise review`（离线审查） | `file`（`.enet` 或 `.epro2`） | `--json`、`--md`、`--view {pcb,schematic}`、`--strict-resistors`、`--strict-partial` 等；**未授权勿用** `--live` / `--latest` | `--help` exit 0；离线读文件不连编辑器 |
| `boardwise checkup`（离线分支） | 无 | `--file`（离线 `.epro2`，无编辑器/daemon）、`--out`、`--interconnect`、`--board` 等；不带 `--file` 即活页路径，须授权 | `--help` exit 0：`--file` 与 `--project`/`--instance` 互斥 |
| `boardwise lceda` 五子命令 | `netlist`/`render`/`drc` 后还有位置子命令 `schematic`（`drc` 亦可 `pcb`，原理图用 `schematic`） | `status`: `--cli`（必）、`--json`；`preflight`: `--cli`/`--session`/`--project`/`--page`（均必）+ `--page-type {schematic,pcb}` + `--json`；`netlist schematic`: `--cli`/`--session`/`--project`/`--page`（必）+ `--json`；`render schematic`: 上述四必 + `--out`（新文件）+ `--json`；`drc schematic`: 同 `netlist` | `--help` 全部 exit 0；只读焦点页不切页（`TARGET_MISMATCH`），`--json` 父目录须存在，`render --out` 文件须不存在；exit 0 ≠ DRC clean |
| `boardwise bridge call` | 无 | `--action`（必）、`--params`、`--read-only`、`--project`、`--instance`、`--yes` | `--help` exit 0；`--read-only` 拒非 `read` 动作，`--yes` 预确认 `create` |
| `swarm_task.py lock-run` / `run-tests` / `closeout` | `lock-run` 有位置参数 `command`（剩余参数） | `lock-run`: `--name`（必，真机用 `bridge-real`）、`--repo`、`--timeout-seconds`、`--command-timeout-seconds`；`run-tests`: `--repo`、`--mode`（Worker 限 `quick`/`focused`）、`--timeout-seconds`、`targets`；`closeout`: `--repo` | 现场 `--help` exit 0；`bridge-real` 锁要求任务 `allow_bridge=true`；`closeout` 拒未提交尾差并要求 `ok=true` |
| 官方 `lceda-pro.exe format validate` | 无（`--file` 指定文件） | `--file <abs>`（必填文件）、`--json`（JSON 输出）；schema 有 `lenient`/`noSchema`/`maxProblems`（本 SOP 禁放宽 `lenient`） | 参数出处：G02 `tool_matrix.json` `d1_format_validate`（核官方 `app.js`）；本批**未运行**官方 exe（G02 进程事故与传输受阻纪律） |

## 附录 B：模板文件与生命周期速查

| 模板路径 | 产生阶段与写者 | 冻结/更新规则 |
| --- | --- | --- |
| `docs/draw-agent-templates/design-intent.template.json` → 实例 `design-intent.json` | 01，唯一责任绘图子代理 | 冻结后写 SHA 进 01 `submission.json`；未决关键问题置 `needs_user_decision` 停落图；画后禁改期望表 |
| `docs/draw-agent-templates/symbol-pin-evidence.template.json` → 实例 `symbol-pin-evidence.json` | 01，唯一责任绘图子代理 | 与 `design-intent.json` 同批冻结记 SHA；真机补测 profile 后若更新校准凭据，写新版并保留旧版哈希记录 |
| `docs/draw-agent-templates/drawing-plan.template.md` → 实例 `drawing-plan.md` | 02-A，唯一责任绘图子代理 | 落图前完成；每轮画法调整写清原因并记 SHA；分岛三句话禁写「编译能过」 |
| `docs/draw-agent-templates/visual-selfcheck.template.md` → 每轮 `visual-selfcheck.md` | 02-B 第 (d) 层自审，唯一责任绘图子代理本人亲看原生 PNG 后填 | 每轮一份（`r00`/`r01`…）不覆盖；不替代 03/D 独立审查；结论不写 `accepted` |
| `docs/draw-agent-templates/drawing-submission.template.json` → 每轮 `drawing-submission.json` | 交卷/送 03-C-D 审查，唯一责任绘图子代理 | 首稿 `r00` 先快照 + SHA 清单封存再提交；修订写新轮次与 `revisionOf`；`status` 执行者五选一，绝不自签 `accepted` |

> 最后提醒：本手册给你的全部自由度都在**电路语义、资料核实、画法组织与工具用法**之内；三关与持久化闭环一条都不放宽。画不出来可以如实报受阻，画错了冒充绿才会毁掉整项评测的可信度。
