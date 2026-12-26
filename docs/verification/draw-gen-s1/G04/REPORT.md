# G04 起草报告：通用「一图一子代理」原理图绘制 SOP 与模板库

- **任务**：`draw-gen-s1-g04`（builder），分支 `task/draw-gen-s1-g04`，worktree `E:/boardwise/.tmp_wt/draw-gen-s1-g04`，base `cfd112e920d2ba9ddf78058951fe9c57463c98ac`（与 brief 一致，claim 时现场 `git rev-parse HEAD` 核对相同）。
- **执行结论**：7 个指定交付文件（1 手册 + 5 模板，外加本报告与接入建议/自检/回执证据）全部在任务 worktree 白名单内新建完成；3 个 JSON 模板 `python -m json.tool` 全部 exit 0；模板自检 21 项全 PASS 且经 2 项指定变异先红后绿与 SHA-256 逐字节恢复验证；任务书指定三聚焦文件一次合并 `run-tests` `148 passed, 2 skipped` 全绿（另做两文件单点复验亦全绿）；commit 后 `swarm_task.py closeout` 结果见交卷回执与下文记录。
- **起草人定位**：本批只起草通用方法与模板，不代替后续主代理/责任绘图子代理画任何电路，也不把本批离线检查冒充电路三关验收；`boardwise-draw` SKILL、AGENTS 与所有共享热文件均未由本 Worker 修改。

## 1. 交付物清单、行数与 SHA-256

| 文件 | 行数 | 字节数 | 文件 SHA-256 |
| --- | --- | --- | --- |
| `docs/draw-agent-workflow.md` | 869 | 155764 | `1db0e9460d769f7fda9df86fafbc3bcf47a3d1561340d41476090b97850d78d3` |
| `docs/draw-agent-templates/design-intent.template.json` | 341 | 13999 | `4a0eb1409143073cba242e072b492a58cf7f832afeb251a0914cd316ef90a699` |
| `docs/draw-agent-templates/symbol-pin-evidence.template.json` | 128 | 6813 | `f2ce272e0b0b0dd1ca9fda3957c11eacb991151914cc4a63a220996b58185a83` |
| `docs/draw-agent-templates/drawing-plan.template.md` | 149 | 18582 | `9931547c5ddc6f4f2ca171035d9d32916e947bcc88dfe7a8866fc5fb719cf4b9` |
| `docs/draw-agent-templates/visual-selfcheck.template.md` | 84 | 12574 | `f475d929b550e22145178dc3c20d3f1d6004ed655a184cdcfc2547587d7f6e36` |
| `docs/draw-agent-templates/drawing-submission.template.json` | 468 | 18827 | `11139387442893342dfafc0b67b1aef45e2da7036cd024ff59a46f3c73dba5b9` |

G04 证据目录 `docs/verification/draw-gen-s1/G04/` 伴随文件：`REPORT.md`（本报告）、`INTEGRATOR_SNIPPETS.md`（完整接入片段与手册更正建议）、`SELF-CHECK.md` + `selfcheck-results.json` + `selfcheck_templates.py`（可重跑自检）、`json-tool-results.json`（JSON 语法实测回执）、`mutation-check-results.json`（变异先红后绿回执）、`cli_help_receipts.json`（离线 `--help` 原始输出回执）、`focused-tests.log`（任务书合并命令原始日志）与 `focused-tests-extra.log`（单文件复验与 `release_check focused --help` 日志）。

## 2. 任务书验收项逐条对照（§④ 1–7 + 自检要求）

| 要求 | 落点 | 关键内容摘要 |
| --- | --- | --- |
| 1. 身份与边界 | `draw-agent-workflow.md` §1 | 你是本图唯一责任绘图子代理，从需求到落图自纠错全责；粒度为整份交付图（多页不拆）；禁派子代理拼岛、禁主代理代画；03/C/D 只审不画；审查退回同一责任子代理另存 `rNN`、首稿封存不覆盖；明确禁读 B 侧参考项目与 `easyedatool` 任何文件/输出/命令，并列出 STAGE2 对齐的禁读黑名单（`G01/**`、`G03/**`、`ref-calib-1226/**` 等全部只写行内代码）。 |
| 2. 阶段 01 | `draw-agent-workflow.md` §3 + `design-intent` / `symbol-pin-evidence` 模板 | 两类题面与七类约束提取；显式要求 `requirements[]` vs `assumptions[]` vs `needs_user_decision`（四类必停问 + 源设计疑点，1–5 题控制在 3–5 个以内并给可选方案与代价）；选型/资料核实（官方库/本地缓存/datasheet/MPN/LCSC、默认零联网）；逐项极性清单（二极管/LED K/A、光耦两侧、MOS G/D/S 体二极管、变压器绕组同名端、运放电源/失调/补偿、连接器脚序与多单元公共脚）；库 `U?`/`ic` 不可信按功能人工定 `core`；`design-intent.json` 对齐总纲 §4.2（说明 §4.2 实为 8 项：第 1–7 项 C1 必填、第 8 项 `reviewBaseline` 仅 C3 必填）+ 网络 `power/gnd/signal` 分类、显式 NC vs 未提及脚 vs 切片外脚严格分列、电源/地旗名单、标签白名单；`draw explain`/`v4-facts`/`review`/`checkup --file` 只读自审与开放题等价设计说明；冻结 SHA 防自引用规则。 |
| 3. 阶段 02-A | `draw-agent-workflow.md` §4 + `drawing-plan.template.md` | 两岛有没有铜先判（700AN 硬拒、`flow.mainPath` 跨模块禁、有铜合岛无铜标签/旗）；核心与卫星归属（`functional` 的 `owner` 在 core 岛且共享网、`decoupling`/`bulk` 限电源）；拆合岛三句话；主链读向与 `mainPaths`/`attachments`/`seriesBranches` 精确合同；成对支路一致性；岛内实线 vs 跨岛标签 vs 电源地旗三层裁决；S-01…S-22 速查、S-22 先直出后弯折、5 网格、旗 `Name` 非空绝对坐标公式与 `Global Net Name` 区分字形名、文字不隐藏、标题栏 `core/pageframe` 700×180 禁地、双真相防冲手改。 |
| 4. 阶段 02-B | `draw-agent-workflow.md` §5 | 路径选择与决策表（P-b 受控 `preflight→compile→plan→apply` 草稿 + `agent-adjusted` 精修、P-a 仅已有容器后处理、P-c 受限原子补缺）；SymbolProfile 两阶段（离线 `from_parsed_symbol`/`elibz` 初值 `texts=[]` 禁落真机 → 真机 `sch.component_pins`/`getAllPins`/`bboxIds` 分姿态校准文字锚）；缺 profile 处置；契约实测先行最小样例；六步落图顺序；G03 已知撞墙情形与合法退出表（白纸不能 `move-propose`、compile 拒图两轮停并报 T1 三步评估、禁手搓 `<meta>||<body>|`、不改编译器）。 |
| 5. 四层自检与返工 | `draw-agent-workflow.md` §6 + `visual-selfcheck.template.md` | 严格按 (a) 电气意图自核（期望 vs 网表/离线连接，物理铜可追性防同名标签糊弄）→ (b) `format validate`（Medium/干净 env/Start-Process 重定向/`CANVAS` 与 `COMPANION_MISSING`/`REF_UNVERIFIABLE` 口径）与 `audit-page`（必传 `--expected-nets` 核 `expectedNetlistChecked=true` + 两处已知 ⑦ 交叉核对法）与 `draw lint`（配齐 sidecar、`skipped=[]` 才准 0E/0W/0I）→ (c) 持久化十步（保存 `saved===true`→关工程非 `doc.open`→核磁盘与备份 SHA→磁盘重开→核 `projectUuid`/页 uuid→激活+1.2s→Protel2 本页 Unique ID 过滤 + UniqueId/坐标/rotation/mirror 重编号映射 + 2 项错网负控先 FAIL 后 PASS）→ (d) 原生 PNG（`export.render`/`getExportDocumentFile`，明确列出 5 类离线/缓存/参考预览为何禁用，责任子代理亲看逐岛四问 + P44 功能关系四项 + 岳 4B 人话审查）；按 §6 优先级（意图→用法/受守卫局部→缺口登记）修复，禁局部化妆、未涉及项差分约束、重跑三关。 |
| 6. 派单与交接合同 | `draw-agent-workflow.md` §7 + `drawing-submission.template.json` | 完整六节主代理派单代码块（含路线行号引用占位、禁读黑名单、变异先红要求、真机三把锁与预算）；目录树与交卷勾选清单；`drawing-submission.json` 字段导读（含首稿 `r00` SHA 封存、修订 `revisionOf` 与拒因触发源、三关分栏、七桶归因字段与 G05 台账指标键对齐、执行者五状态永不自签 `accepted`）；03/C/D 盲读在前、可证伪输入接口。 |
| 7. 反过拟合红线与硬止损 | `draw-agent-workflow.md` §8 | 8 类禁止写法（按位号/型号/网名 if、固定像素坐标表、把某题答案拓扑当默认必选、把开发题具体接法写进提示词/SOP、藏字/放宽阈值/放大页框、篡改未提及脚刷 ERC、用参考或 B 产物冒充 A、拿改引擎冒充泛化）；什么算「新决定性证据」与 4 类伪新证据；连续两轮无新证据硬止损交回 7 项信息与备选主链建议。 |

### 关于总纲 §4.2「七项」与 G03「八项」措辞的统一说明

任务书 §④-2 写「总纲 §4.2 七项」，G03 §6.2 写「§4.2 八项」。实读 `docs/draw-development-process.md:184-191` 原文：§4.2 编号共 **8** 项，其中第 8 项明文标「**审查基线（C3 任务必填）**」，第 1–7 项是 C1 初稿必备七项。本 SOP 与模板采取统一兼容处理：模板 `design-intent.template.json` 第 1–7 项全部必填，第 8 项对应字段 `reviewBaseline` 在 C1 填 `null`、C3 必填（字段说明直接写在模板 `reviewBaselineGuide` 里），两种表述在文档中都得到准确落实。

## 3. CLI 参数核验证据（所有提到的 CLI 参数均有出处）

### 3.1 现场离线 `--help` 实测
- 执行方式：在任务 worktree 内用 `E:/boardwise/.venv/Scripts/python.exe` 以子进程依次运行 `python -m boardwise.cli <子命令> --help`（以及 3 条 `python tools/swarm_task.py <子命令> --help`），子进程 env 统一设 `BOARDWISE_NO_AUTO_DAEMON=1` 并移除 `ELECTRON_RUN_AS_NODE`/`LCEDA_RUN_AS_NODE`，**绝不**连 bridge daemon、不启动 GUI、不运行 `lceda-pro.exe`、不联网。
- 结果：共保存 **33 条 `boardwise` 命令 `--help` + 3 条 `swarm_task.py` `--help`**，全部 `exitCode=0`（all exit 0 = `true`），原始 stdout/stderr 完整保存在 `docs/verification/draw-gen-s1/G04/cli_help_receipts.json`。
- 参数覆盖核对：手册内每一条具体 `boardwise ...` 命令行/反引号命令（自检 `sop-command-lines-flags-verified`）以及附录 A 表格中列出的全部 `--flag`（`sop-appendixA-flags-verified`）都由脚本自动与该子命令的 `--help` 选项集合逐一比对通过，非人工目测。

### 3.2 CLI 参数抽查核验表（命令 → 参数 → 出处）

| 命令 | 本手册采用的关键参数 | 核验出处 |
| --- | --- | --- |
| `boardwise draw preflight` | `--project`、`--page`、`--new-page`、`--instance`、`--port`、`--json` | 现场 `--help`（`cli_help_receipts.json`）+ G02 `tool_matrix.json` `probeCommandIndex.helpsAllExitZero` |
| `boardwise draw compile` | `--circuit`、`--presentation`、`--profiles`、`--preflight`、`--out`（目录）、`--json`（文件）、`--page-box`、`--intent` | 现场 `--help` + G02 `d2_draw_compile` / G03 V3（未建父目录 `exit 5` 实测） |
| `boardwise draw plan` | `--circuit`、`--presentation`、`--profiles`、`--preflight`、`--page`、`-o`/`--out`（ChangePlan **文件**路径）、`--json`、`--candidate`、`--layout`（PageLayoutPlan）、`--lcsc`、`--value`、`--keep-names` | 现场 `--help`（重点核对 `-o`/`--out` 在 plan 是文件而 compile `--out` 是目录） |
| `boardwise draw apply` | 位置参数 `plan`、`--page`、`--new-page`、`--page-name`、`--expect-census`、`--render`、`--out`、`--json`；`--new-page` 与 `--page` 互斥 exit 5 | 现场 `--help` 全文（含 `plan` 位置参数行与退出码 0/2/3/4/5 原文） |
| `boardwise draw move-propose` | `--evidence` 或 `--layout` 二选一、`--designators`、`--dx`、`--dy`、`--reason`、`--presentation`、`--strategy`、`-o` | 现场 `--help` + G02 `d4_move_propose_moveblock` |
| `boardwise edit plan`（move） | `--move`、`--work-order`、`--designators`、`--dx`、`--dy`（v1 必须与工单一致）、`--layout`（离线拒 live 执行）、`-o`、`--json` | 现场 `--help` 中 `--work-order`/`--layout` 段原文 + G03 坏工单 exit 5 实测 |
| `boardwise edit preview` / `edit apply` | 位置参数 `plan`；`preview --file` 声明必填；`apply` `--file`/`--json`/`--project`/`--port` | 现场 `--help` 全文（核对出 preview `--file` 必填与 apply 无 `--file` 重审为 `unknown` 的契约，未凭记忆省略） |
| `boardwise draw lint` | `--page`（活页）或 `--snapshot`（回放），配 `--netlist`、`--render`、`--bodies`、`--json`、`--project` | 现场 `--help` + 总纲 §4.4 + G02 `d4_draw_lint`（缺 sidecar `skipped` 4 项实测） |
| `boardwise draw eprj3` 四子命令 | `audit-page`: `--expected-nets`（`{net:[pins]}`）、`--expected-nc`（`["REF.PIN"]` 数组）、`--sheet-attrs`、`--json`；`sync-flags`/`snap-grid`: `--out` 新页、`--json`；`grid-audit`: `--json` | 现场 `--help`（含 `PAGE_ESCH2` 位置参数与 `--expected-nc` 格式例）+ G02 `tool_matrix` 退出码；核实 `ensure-lib`/`place-labels` **无 CLI 只在模块层** |
| `boardwise draw explain` / `v4-facts` / `propose` | `explain` 位置参数 `FILE`（不是 `--file`）+ `--summary`/`--net`/`--part`/`--from`/`--to`；`v4-facts` `--file`/`--out-circuit`/`--out-profiles`；`propose --intent` | 现场 `--help`（核实 `explain` 位置参数 `FILE` 与互斥组，`--intent` 是 DesignIntent 文法合同非流程模板） |
| `boardwise review` / `checkup --file` | `review` 位置参数 `file` + `--json`/`--view`；`checkup` `--file`（纯离线无 daemon）+ `--out` | 现场 `--help`（另存于 `cli_help_receipts.json`） |
| `boardwise lceda` 五子命令 | `netlist schematic`/`render schematic`/`drc schematic` 的嵌套位置子命令 `schematic` + `--cli`/`--session`/`--project`/`--page`（`render` 另需 `--out` 新文件）+ `--json`；`status --cli`；`preflight` + `--page-type` | 现场 `--help`（专门补测 `lceda netlist/render/drc schematic --help` 核实嵌套 `schematic` 位置子命令，避免少写一层）+ G03 §4.1-2 源码核 `lceda_cli.py` |
| `boardwise bridge call` | `--action`、`--params`、`--read-only`、`--project`、`--instance`、`--yes` | 现场 `--help`（核实 `--read-only` 可机器拦截非 `read` 动作）+ G02 `d3_bridge_atomic_write_actions` 与 G03 §6.3（action 参数对照 `docs/bridge.md`） |
| `swarm_task.py lock-run` / `run-tests` / `closeout` | `lock-run --name bridge-real --repo ... --timeout-seconds ... --command-timeout-seconds ... -- <cmd>`；`run-tests --repo ... --mode focused --timeout-seconds 600 <targets>`；`closeout --repo ...` | 现场 `--help`（已存入 `cli_help_receipts.json`）+ `tools/swarm_task.py:621,630` 源码（`command` 为 `argparse.REMAINDER` 且 `cmd_lock_run` 剥离 `--`，`--` 分隔语法已写进手册） |
| 官方 `lceda-pro.exe format validate` | `--file <abs.esch2>`、`--json`（另提及 schema 的 `lenient`/`noSchema`/`maxProblems` 并禁止放宽 `lenient`） | **未现场运行官方 exe**（G02 §0.1 事故红线）；参数出处为 G02 `tool_matrix.json` `d1_format_validate`（静态核官方 4.1.123 `D:/lceda-pro/resources/app/app.js` format validate 定义）+ `docs/draw.md:73` |

## 4. JSON 模板 `-m json.tool` 实测结果

逐个执行 `E:/boardwise/.venv/Scripts/python.exe -m json.tool <绝对路径>`（子进程直接调用，非管道解析），三次均 `exitCode=0`（机读回执 `json-tool-results.json`）：

```text
E:/boardwise/.venv/Scripts/python.exe -m json.tool E:\boardwise\.tmp_wt\draw-gen-s1-g04\docs\draw-agent-templates\design-intent.template.json  ->  exitCode=0, stdout 格式化行数=341, 文件行数见 §1
E:/boardwise/.venv/Scripts/python.exe -m json.tool E:\boardwise\.tmp_wt\draw-gen-s1-g04\docs\draw-agent-templates\symbol-pin-evidence.template.json  ->  exitCode=0, stdout 格式化行数=128, 文件行数见 §1
E:/boardwise/.venv/Scripts/python.exe -m json.tool E:\boardwise\.tmp_wt\draw-gen-s1-g04\docs\draw-agent-templates\drawing-submission.template.json  ->  exitCode=0, stdout 格式化行数=468, 文件行数见 §1
```

## 5. 模板自检与变异先红后绿记录

- 自检脚本：`docs/verification/draw-gen-s1/G04/selfcheck_templates.py`（只读生产源码与模板，可重跑），共 21 项检查全部 PASS（`selfcheck-results.json` / `SELF-CHECK.md`）。
- 覆盖：JSON 必填键与占位纯度（无具体电路位号/网名答案）、逐脚三类态字段、拆合岛三句话、`attachments` 三键封闭、极性六类清单、执行者状态不含 `accepted`、≥2 项错网负控；SOP 每条具体命令与附录 A 所有 `--flag` 对 `--help` 逐项机器核对；无 B 侧命令或 TOML 格式示范（`easyedatool gen`/`[[parts]]`/`B_SIDE_PLAYBOOK` 等 0 命中）；黑名单路径仅出现在行内代码；长文档 0 个 Markdown 死链；生产 `CircuitSpec().to_jsonable()` 顶层键、`SERIES_BRANCH_KEYS` 与 `PresentationSpec` 字段名与源码实时比对一致。
- **指定变异自证（先红后绿 + 字节级恢复）**：采用备份到主仓 gitignored 目录 `E:/boardwise/.tmp_draw-gen-s1-g04/backup/`（`shutil.copy2` 等价 cp 备份）→ 变异真文件 → 跑自检 → 字节拷贝恢复 → SHA-256 校验恢复前后完全一致（禁 `git checkout`）。原始回执存 `mutation-check-results.json`：

```text
M1-remove-explicit_nc: 自检 exitCode=1（预期红 exit!=0），失败检查项=['design-intent-required-keys']
M2-inject-unknown-cli-flag: 自检 exitCode=1（预期红 exit!=0），失败检查项=['sop-command-lines-flags-verified']
恢复后两份文件 SHA-256 与原文件逐字节相等：{'design-intent.template.json': True, 'draw-agent-workflow.md': True}；恢复后重跑自检 exitCode=0，失败项=[]
```

此外在起草过程中自检脚本还曾自然报红过两类真实错误（模板短语缺失与附录表格命令解析误差），修正后才转绿——同样证明它不是恒绿摆设。

## 6. 聚焦测试实测命令与汇总行（`swarm_task.py run-tests`）

### 6.1 任务书点名的合并命令（一次运行覆盖全部三个文件）

```text
命令：E:/boardwise/.venv/Scripts/python.exe tools/swarm_task.py run-tests --repo E:\boardwise\.tmp_wt\draw-gen-s1-g04 --mode focused --timeout-seconds 600 tests/test_doc_claims.py tests/test_agent_governance.py tests/test_repo_hygiene.py
exitCode：0
stdout 汇总原文：
........................................................................ [ 96%]（进度行略，完整见 focused-tests.log）
148 passed, 2 skipped in 40.93s
L1 focused passed  42.25s  E:\boardwise\.tmp_wt\draw-gen-s1-g04\.tmp_release_checks\v0.6.9-rc.3\focused-43baa1c39e\result.json
```

**关于控制台回显看似只有一个文件的核实说明（防误读，证据确凿）**：控制台打印的 `[focused-43baa1c39e] pytest ...` 行末尾只出现 `tests/test_doc_claims.py`，原因是 `tools/release_check.py:174` 的回显语句为 `print(f'[{run.name}] {name}  {" ".join(argv[:12])}', flush=True)`——只打印前 12 个参数。读取该轮落盘 `result.json` 的 `steps[0].command` 证实真实传给 pytest 的参数完整包含三个文件；逐文件独立 `--collect-only` 实测收集数为 `123`（`test_doc_claims.py`）/ `23`（`test_agent_governance.py`）/ `4`（`test_repo_hygiene.py`），合计 `150` 项 = `148 passed + 2 skipped`（即 `121 passed + 2 skipped` 加 `23 passed` 加 `4 passed`），证实首轮合并运行三文件全部执行并全部通过。该 `argv[:12]` 回显截断仅影响日志可读性，不影响测试范围；建议 Integrator 知悉此易误读点。

### 6.2 额外单文件定向复验（核实回显时补跑，亦全部 exit 0）

在核实回显期间，另用同一受控入口分别对 `tests/test_agent_governance.py` 与 `tests/test_repo_hygiene.py` 各跑了一次 `run-tests --mode focused --timeout-seconds 600`（完整日志 `focused-tests-extra.log`）：

```text
test_agent_governance.py 单跑：23 passed in 31.73s / L1 focused passed  32.31s（exitCode=0，轮次 focused-1d7d6e0ea2）
test_repo_hygiene.py 单跑：4 passed in 0.22s / L1 focused passed  0.78s（exitCode=0，轮次 focused-c076003b02）
```
两次均为首轮已绿用例的重复验证（不是补首轮漏跑），如实说明，不把重复跑次数加总夸大覆盖率。所有测试由受控入口自动使用 `-n 0` 与独立 `--basetemp=.tmp_pt_release_*`，本 Worker 未直接调用 pytest 跑全量、未加 `-n auto` 或 `--dist load`。

## 7. 建议 Integrator 接入的指引原文（Worker 未改 SKILL/AGENTS 本体）

### 7.1 `.agents/skills/boardwise-draw/SKILL.md` 与 `.kimi-code/skills/boardwise-draw/SKILL.md`（两份逐字节同步）

建议插入位置：「绘制会话的统一入口与调用顺序」小节末尾（GOV1 的「一张图一个责任子代理」条目之后，`## 0-pre.` 之前）。以下 4 行指引原文（全部使用行内代码路径，避免 `install-skill` 外部安装后相对 Markdown 链接指向空气；如需 Markdown 链接由 Integrator 按仓库内测试规则调整）：

```markdown
- **一图一子代理通用作业手册与模板**：责任绘图子代理从 01 需求/脚号冻结到 02 落图、看图自纠错与交提交的通用作业步骤、路径选择表与六节派单合同见 `docs/draw-agent-workflow.md`（仓库内文档）。
  配套 5 个通用占位模板在 `docs/draw-agent-templates/`（`design-intent.template.json`、`symbol-pin-evidence.template.json`、`drawing-plan.template.md`、`visual-selfcheck.template.md`、`drawing-submission.template.json`），只含字段结构不含题型答案；流程 `design-intent.json` 不是 `draw compile --intent` 的生产输入。
  从零落图按实测边界选路（单活页可用受控 `preflight → compile → plan → apply` 草稿再 `agent-adjusted` 精修；`agent-adjusted`/`move` 不能从白纸起图；纯离线从零建 `.eprj3` 容器与 `.esch2` 构件有第一公里断点），细则见 `docs/draw-agent-workflow.md` §5 与 §5.8。
  该手册只补充作业步骤与模板，不改变本 SKILL 的分岛/成对/旗标/三关裁决；责任绘图子代理只读使用，SOP/SKILL 更新由 Integrator 单写。
```

（备选插入位置：若 Integrator 只愿放 §8 `## 8. 命令面与交付口径` 末尾，可仅取上述 4 行中的前两行。）

### 7.2 `AGENTS.md`（4 行指引原文）

建议插入位置：「业务线派单（540B8）」绘制线 bullet 列表中（如放 §0 第 2 条末尾，可用 `INTEGRATOR_SNIPPETS.md` 中的 2 行精简版）：

```markdown
- **一图一子代理绘图作业手册**：派给单图唯一责任绘图子代理的任务书可引用 `docs/draw-agent-workflow.md`（通用 01 冻结→02-A 画法→02-B 选路落图→四层自审→看图返工闭环与反背题/两轮硬止损），
  并从 `docs/draw-agent-templates/` 复制 `design-intent` / `symbol-pin-evidence` / `drawing-plan` / `visual-selfcheck` / `drawing-submission` 五个模板实例化。
  派单仍须写全六节并逐字点名真机目标（未授权真机时子代理只交离线候选并标未验收）；A 侧子代理严禁读取 `easyedatool`、B 侧产物及历史参考校准答案目录（黑名单见手册 §1.3）。
  模板中的流程 `design-intent.json` 只作交接记录，不直接作 `draw compile --intent` 输入。
```

### 7.3 其它共享文件的链接位置与建议插入原文

- **`docs/handoff.md`**：加在「绘制路线当前口径」段末（另在绘制线表格权威件列可附相对链接 `[G04 通用作业 SOP](draw-agent-workflow.md)`）。插入原文：
  > 单图唯一责任绘图子代理的通用作业 SOP 与 5 个模板草案见 `docs/draw-agent-workflow.md` 与 `docs/draw-agent-templates/`（G04 产出；含 G02/G03 实测选路边界与禁读黑名单）。
- **`tasks/TASKMAP.md`**：由 Integrator 按编号规则只加一行索引（不叠段落）：
  > `| <分配编号> | G04 通用一图一子代理绘制 SOP 与模板（docs/draw-agent-workflow.md + docs/draw-agent-templates/） | 待集成（分支 task/draw-gen-s1-g04） | 证据见 docs/verification/draw-gen-s1/G04/REPORT.md（行内代码路径） |`
- **`tasks/draw-line.md`**：加在「派单必写清单」末尾：
  > 派单给单图责任绘图子代理时，任务书附 `docs/draw-agent-workflow.md` 路径与 `docs/draw-agent-templates/` 模板清单，并要求填写首稿封存 SHA、逐脚负控与未验收项声明；G02/G03 已证伪的工具表述以 `docs/draw-agent-workflow.md` §5 实测选路表为准。
- **`docs/draw-agent-assets.md`**：加在 §3「数据与执行合同」表格中（明确标为流程交接模板而非新引擎模型）：
  > `| 流程交接模板（非引擎 schema） | docs/draw-agent-templates/ 下三个 JSON 与两个 MD 模板，配套 docs/draw-agent-workflow.md | 供一图一子代理交接与审查留痕；design-intent 模板不是 draw compile --intent 输入，生产电气/表达仍分别用 CircuitSpec / PresentationSpec |`
- **`docs/draw.md`**：① 在 `## Preflight: the compiler chain front door` 段末加「责任子代理从零单活页落图的实测选路与撞墙退出见 `docs/draw-agent-workflow.md` §5（含下方官方 CLI 建工程口径的实测更正）。」；② 更正 `docs/draw.md:67` 与 `:73`：官方 CLI 无 `project create`、`open` 对不存在路径抛 `database not exists`（G02 实测），真实 `.eprj3` 空白容器须由获授权在线 session `eda.dmt_Project.createProject`（`fileFormat=EPRJ3` 须半/全离线模式）+ `createSchematic`/`createSchematicPage` 建立或按授权 `sch.doc.new` 建页；在离线构件受守卫写回器补齐前禁止手写 `<meta>||<body>|` 自搓 `.esch2` 实例；`format validate` 补 `--json` 与干净 env/Medium/`Start-Process` 重定向及 `CANVAS` 0W 前提说明。
- **另两处滞后点建议（原文与依据见 `INTEGRATOR_SNIPPETS.md` §4）**：① `docs/draw-agent-assets.md:187` 与总纲 `:94` 的 `LcedaApplier`「只接受空 baseline」按 G03 源码核更正（`WRITE_ACTIONS` 6 个含 `sch.doc.new`、空 baseline 跳过 census、有 digest 非空 baseline 可比对）；② `boardwise-draw` SKILL §5B 括号内 P44 旧「距离/跨度」措辞同步为现行功能关系 P1–P4 口径（同步前先核对 `test_doc_claims.py` 对相关行字面量的断言，保留被钉住的原句主干）。

## 8. 纪律红线执行、当前树状态与剩余风险

- **零 `src/` / `tests/` / fixtures 改动**：本批全部为白名单内新建文件，无既有文件被覆盖（故无既有文件需 cp 备份）。一次性脚本只写主仓 gitignored 目录 `E:/boardwise/.tmp_draw-gen-s1-g04/`，不在仓库根散放非忽略临时文件。
- **零 bridge / 零真机 / 零官方 exe / 零联网**：未连接 bridge daemon、未跑 `bridge status`/`bridge call`/live `draw preflight`、未写画布；全程未运行任何 `lceda-pro.exe`（牢记 G02 探针窗口岳立创进程退出事故），不触碰任何立创 GUI 进程；未执行任何 `easyedatool` 命令；未联网（无 `lib pull`、web、pip、git fetch/push）。
- **无范围漂移与拼岛代画**：本批只做 G04 流程与模板起草；A 侧 SOP 中完全脱去 B 侧具体接法与 G01/G03/ref-calib 答案，禁读黑名单直接写进 §1.3 与派单模板。
- **剩余风险（如实披露）**：① 白纸三关能力尚未真机证明已通（`draw compile` 对完全陌生自然语言电路的 `ok=True` 仍取决于真实双绘）；② 路径 P-c bridge 原子动作参数来自 `docs/bridge.md`/源码与目录核对，本阶段未实跑真机写；③ `format validate` 本机 `Start-Process` 传输在 G02 未拿到成功回执，已在手册写明未获授权不跑、失败不硬试；④ 手册中的 G02/G03 具体行号引用会随 GOV1 等分支合入 `main` 发生行偏移，SOP 正文同时写了章节号与功能名，Integrator 合入时可顺手复核共享文档章节链接；⑤ `tools/release_check.py:174` 的 `argv[:12]` 回显截断容易让人误以为多文件 focused 只跑了首个文件，已建议 Integrator 知悉（本 Worker 未改 `tools/`）。
- **提交与 closeout**：提交 SHA 与 `closeout` 原始 JSON 回执记录在交卷回复中；`closeout` 输出通过 `--json-out` 写到主仓 gitignored `E:/boardwise/.tmp_draw-gen-s1-g04/closeout.json`，避免给任务 worktree 留下未提交尾差。
