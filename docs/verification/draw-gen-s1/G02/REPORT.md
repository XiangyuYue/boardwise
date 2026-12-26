# G02 — boardwise 通用绘图工具真实能力与白纸缺口盘点

- 任务 ID：`draw-gen-s1-g02`；角色：builder（G02 只盘点与离线探针，不画图、不改引擎、不画 B 侧）
- 分支：`task/draw-gen-s1-g02`；worktree：`E:/boardwise/.tmp_wt/draw-gen-s1-g02`；`base_sha`：`cfd112e920d2ba9ddf78058951fe9c57463c98ac`
- 解释器：`E:/boardwise/.venv/Scripts/python.exe`；日期：2026-12-26
- 机读矩阵：`tool_matrix.json`（schema `boardwise.g02ToolMatrix/1`，同目录）；精选只读探针回执：`probe_evidence/01_*.json` … `probe_evidence/09_*.json`（均为纯 `.json`，不触 `.esch2` 容器卫生闸）。
- 本文所有本地 gitignored/临时路径一律写行内代码、不作 Markdown 链接；全文不挂外链。

## 0. 置顶安全事件与红线执行声明（主代理请先读这一节并立即上报岳）

### 0.1 岳原 5 个立创 GUI 进程在本批官方 CLI 探针窗口内退出（重要事故如实报告）

- **事实**：岳原有的 5 个 `lceda-pro.exe` 进程（PID `48884` 主进程、`12820` crashpad、`37816` gpu、`7204` network utility、`36304` renderer，启动时间均为 `2026/12/22 23:06:11–14`）目前已**全部不在系统中**。当前系统内**没有任何** `lceda-pro.exe` 进程（包括本批探针子进程也零残留）。
- **时间线（全部有落盘时间戳/回执文件可复核）**：
  1. `12:16:52–12:17:53`：第 1 轮官方 CLI 探针（继承 shell 的 `ELECTRON_RUN_AS_NODE=1`，Python `subprocess.run(..., timeout=20)` 管道捕获）跑 `--help`、`format validate --help`、`format validate --file <min_empty.esch2>`，三条均 20s `TimeoutExpired`。结束后立即只读 `Get-CimInstance Win32_Process -Filter "Name='lceda-pro.exe'"`，**上述 5 个 PID 与 CreationDate 全部健在**。
  2. 静态查 `D:/lceda-pro/resources/app/app.js` 找到原因：`VW=["ELECTRON_RUN_AS_NODE","LCEDA_RUN_AS_NODE"]`，`JW(t,e)=t&&!NTe(e)&&!e[CTe]` 要求环境里没有这两个变量才进入 CLI 分支；`ELECTRON_RUN_AS_NODE=1` 下 `lceda-pro.exe` 走纯 Node 跑 `app.js` 挂住。
  3. `12:19:31.6–12:19:59.3`：第 2 轮 `probe_official_cleanenv.py` 在子进程 env 中去掉 `ELECTRON_RUN_AS_NODE`/`LCEDA_RUN_AS_NODE`/`LCEDA_CLI_NO_NODE_MODE` 后顺序跑了 4 条：`--help`（14.358s）、`format --help`（2.246s）、`format validate --help`（1.733s）、`format validate --file <min_empty.esch2>`（9.271s），全部 `exit=1`、`stdout` 仅 `"\r\n"`、`stderr` 为空，**4 条全部 `timeout: false`**（未触发脚本中的 `taskkill` 分支）。
  4. **退出时刻**：`window-state.json`、`DIPS`、`Local Storage\leveldb\003568.log`、`Session Storage\000143.log` 与 `Documents\LCEDA-Pro\logs\warn\20261226.log` 的最后写入时间**全部是 `2026-12-26 12:19:58`**——恰好落在第 2 轮最后一条命令运行窗口内（`12:19:50–12:19:59`）。
  5. 最后一条应用日志：`[2026-12-26 12:19:58] [ERROR] [APP] [X-LC-ID-0+EOouQpekI5AA==] [folder-watch] chokidar degraded, snapshot takes over E:/LC Project/test V4`——退出前该实例在 watch 工程 `E:/LC Project/test V4`。
  6. `12:23:59–12:24:00` 第 3 轮 `Start-Process` 文件重定向尝试（`--help` 与两例 `format validate`）中，三条 `$p.WaitForExit` 都在 0.3–0.4s 落入 `timedOut` 分支（`rc=-999`、out/err 文件 0 字节），脚本记录的 `finalPids` 已是 `[]`。此时**没有命中岳的原 5 进程**（它们 12:19:58 已退出）。
- **排除项与未完全定因部分（不夸大也不淡化）**：
  - 已排除：本批**从未**对 `7204/12820/36304/37816/48884` 显式调用 `Stop-Process`、`taskkill` 或 `kill`；第 2 轮 4 条命令无一超时，因此脚本里的 `taskkill /PID <child> /T /F` 一次都没执行。Windows `Application` 事件日志最近 40 分钟**没有任何** `lceda-pro` 的 Application Error / WER / 挂起记录；`window-state.json` 与本地存储同时刷盘，属于**优雅退出**而非崩溃。
  - 未完全定因：确切宿主内部退出触发链无直接回执（标 `unknown`）。最可能方向是去 `ELECTRON_RUN_AS_NODE` 后启动的第二个 Electron 实例在单实例/user-data 锁/本地 bridge server endpoint 或参数意图分流（`--help`/`format validate` 在 `app.js` `nl`/`LW` 路径）上与原宿主会话交互触发了原实例退出；具体内部调用需宿主源码或岳侧确认。
- **本批处置（未掩盖、未扩范围）**：发现后立即永久停止一切 `lceda-pro.exe` 调用；**没有重启 GUI**（重启会擅自开窗口、触发工程恢复写入并改变岳桌面现场，且无法保证未保存内容）；没有做任何 bridge 连接；之后所有补测严格纯离线。原始回执与 PID/时间戳对照完整保存在 `probe_evidence/08_official_cli_probes_and_incident.json`。
- **给主代理/岳的后续动作**：请立即告知岳其 12-22 打开的立创实例已退出，重新打开时请留意 `E:/LC Project/test V4` 等工程的磁盘恢复/未保存改动提示；后续任何真机/官方 CLI session 探针须由岳或主代理重新指定目标与窗口。本条不影响 G02 离线源码与 `.esch2` 探针证据的真实性，但官方 CLI 本机正向回执因此停测。

### 0.2 其它红线执行声明

- `src/`、`tests/`、fixtures 既有文件、`AGENTS.md`/`SKILL`/`TASKMAP`/`handoff`/`draw.md`/`draw-agent-assets.md` 等共享文档：**零修改**。
- bridge / daemon：所有 boardwise CLI 探针统一设 `BOARDWISE_NO_AUTO_DAEMON=1`，只跑 `--help` 或明确离线文件的子命令；**从未连接 bridge、从未拉起 daemon、从未执行任何画布写**。
- 联网与删除：零联网（无 LCSC/lib pull/pip/web fetch）；零删除命令；所有临时产物只写在任务 worktree 已 gitignore 的 `.tmp_g02_probe/`（不入 git）。

## 1. 一句话总答：今天「从零画出器件和连线」到底能走哪条路

1. **离线纯文件路（`.eprj3` 手册路）存在一处「第一公里」断层**：
   - 手册（`docs/draw.md:67`、`docs/draw-development-process.md:83`）写「官方 `lceda-pro` CLI 新建独立 `.eprj3` → 离线写 `.esch2` → `format validate`」。但本批静态核官方 4.1.123 命令树并读 `openProject` 源码证实：**官方 CLI 没有 `project create` 子命令，`open --path` 对不存在路径直接抛 `database not exists`**。真实建工程接口是编辑器内的 `dmt_Project.createProject` / `dmt_Schematic.createSchematic` / `createSchematicPage`（须在线 session `invoke`，且 `fileFormat=EPRJ3` 仅在半离线/全离线模式生效）。
   - `eprj3gen` **不是生成器**：它的 8 个公开函数只做旗 `Name` 坐标同步、5 网格审计/吸附、库前缀块补齐（块须自带）、标签位置建议（不写回页）和 Gate 1 自审；**没有**一个函数能把「一组器件+坐标+旋转+导线折点」变成 `.esch2` 的 `COMPONENT`/`WIRE`/`LINE`/`ATTR` 记录，也不读写 `.eprj3` 容器。今天走离线 `.esch2` 路线的 Agent 实际上必须**手写 `<meta>||<body>|` 记录流**——这既没有受守卫生成器托底，又紧贴 AGENTS §0.3 禁止手搓底层序列化的边界。
2. **活页受守卫公开 CLI 能落新器件+导线的入口只有编译器链 `draw preflight → draw plan → draw apply`（吃 `draw-module` 计划）**：它会放件→逐件 pin 回读对 `dx/dy`→画线→放旗→网表/画布双回验→保存→原生渲染；但只接受 `draw plan` 产出的编译计划，**不能**直接表达「Agent 指定任意一个器件放在某坐标并连到某网」。`draw compile` 本次在两组测试 fixture 上实测 `exit 0 / ok=true`，但 `delivery.ok=false / status=unverified / visualReview=required`——只是草稿。
3. **`edit plan` / `edit apply`（`ChangePlan`）不支持通用新增器件与自由连线**：`SUPPORTED_KINDS` 六值里，`add-component` 只是 `decap-required-caps` 去耦电容审查修复（须 `--report` + `--lcsc`，落点由 live 页规则算，不由 Agent 给任意坐标）；`patch-pin` 只修既有件某脚连接；`insert-subcircuit` 只有 `rc-lowpass` 和 `divider` 两个模板；`move-block` 只动旧件；`component-value` 只改值。没有 `place`/`place_component`/`place_wire`/`add_wire`/`flag` 这些通用 `change.kind`。
4. **底层原始 bridge 原子动作确实有全部放置原语，但拼装起来不等于受守卫整图执行器**：`sch.place_component`、`sch.place_wire`、`sch.place_power`、`sch.place_netlabel`、`sch.place_text`（纯装饰无电气）、`sch.delete_primitives`、`sch.modify_primitive`、`sch.move_attribute`、`sch.set_component_attribute`、`sch.set_pin_no_connected` 都在目录里（`bridge --help` 离线实测 exit 0）。`bridge call` 可以逐个调它们放件连线，但跨原语没有 `moveblock` 的整组 after-proof 和逐脚 netlist identity 合同，中途失败不会自动回滚已放件，且 `docs/draw.md:67` 明确禁止用逐件画布放置 API 拼新多页工程。
5. **`LcedaApplier`（`lcedaapply.py`）能经官方 `invoke` 放件/线/旗/标签，但只是内部 Python 类**：只收 `draw-module`、拒 `attribute_moves` 和 `value_key`/`valueVisible=False`、无公开 CLI verb、不自动选 session/page、`save` 默认 False。普通子代理在 CLI 层调不到它。
6. **Gate 1/Gate 2/Gate 3 工具链齐全于「已有合格工程之后」，不齐全于「从零生成合格工程」**：`format validate`、`audit-page`（有内部 T 等口径缺口）、`draw lint`（须 sidecar 齐全且 `skipped` 为空）是离线自审闸；Gate 2（重载后 Protel2 逐脚）与 Gate 3（`export.render`/`getExportDocumentFile` 原生 PNG 独立盲读 + 主代理亲看）必须真机闭环，离线 SVG 预览一律不能替代。

## 2. Top 8 真实可用入口（按今天单个子代理可复用程度排序）

| # | 入口 | 今天能用来做什么 | 前置输入 | 证据等级与回执指针 | 关键边界 |
| --- | --- | --- | --- | --- | --- |
| 1 | `boardwise draw eprj3` 四子命令 + `eprj3gen` 模块层 | `sync-flags` 写旗 Name 绝对坐标、`grid-audit`/`snap-grid` 5 网格、`audit-page` Gate 1 自审；Python 层 `ensure_flag_library_blocks`/`plan_label_placement` | 已存在的 `.esch2`；`audit-page` 须给 `--expected-nets` 才核网表；库块映射须自带 | `离线探针本次实测通过`：`sync-flags` checked=1/updated=1（`(null,null)`→`(240,275,CENTER_MIDDLE)`）exit 0；`grid-audit` exit 1、`snap-grid` exit 0；`plan_label_placement` 正常入参 `placed`（`probe_evidence/02,04`） | 不是布局/生成器；内部 T 漏并、负 y `outside-sheet` 误报；未识别旗 `checked=0` 仍 exit 0；`--out` 拒原地覆盖（in-place exit 2） |
| 2 | `boardwise draw compile` | 离线编译 `CircuitSpec + PresentationSpec + SymbolProfile` 出 LayoutPlan/SVG 草稿与拒因 | 三件套 JSON；`--out` 与 `--json` 父目录须先建 | `离线探针本次实测通过`：`mcu_synthetic` 与 `rc_replay_t0` 均 exit 0、`ok=true`、candidates=1（`probe_evidence/05`） | `route=automatic`；`delivery.ok=false`/`unverified`/`visualReview=required`；P44 全 `unverified`；缺目录时 exit 5；辅助链非主决策器 |
| 3 | 官方 `lceda-pro.exe format validate --file <abs> --json` | 纯离线格式/结构/跨原子引用/schema 校验（不需编辑器 session） | 完整 eprj3 记录流文件；干净 Medium 环境（去掉 `ELECTRON_RUN_AS_NODE=1`）+ 文件重定向 | `有历史离线证据未重跑`：丙校准 17/17 `ok=true, 0E/1W(COMPANION_MISSING)`（`docs/verification/ref-calib-1226/metrics/official_format_validate.json`），徽章三页 0E/0W（`docs/releases/v0.6.9-rc.2-verification.md:68`）。本批 CLI 传输受阻（`probe_evidence/08`） | 手册未写 `--json` 与重定向/环境变量要求；严格 0W 需 `CANVAS` 等完整字段；本批未拿到本机成功回执（官方探针已因 0.1 事故停测） |
| 4 | `boardwise draw preflight → draw plan → draw apply` | 公开受守卫活页落图：把编译 `draw-module` 候选写成器件、回读 pins 后连线放旗、回验保存出图 | CircuitSpec/PresentationSpec/profiles、`--lcsc` 补缺、preflight 实测图幅、`--page` 或 `--new-page`、写授权活页 | `仅代码存在`（三命令 `--help` 本次 exit 0 核对合同；历史真机/批次证据另记，本批未执行写，`probe_evidence/01`） | 只吃 `draw-module` 计划；图幅读不到拒落且手工 `--page-box` 不能放行；编译拒图/`agent-adjusted` 时不接任意手摆意图 |
| 5 | `agent-adjusted`：`draw move-propose → edit plan --move → moveblock → edit apply` | 既有底稿的整块平移、单未镜像件 0/90/180/270 旋转、窄附件 keep/move-to/move-with-group、显式 wirePaths、700T 同形旗替换等 | 既有 V4 页证据或编译 LayoutPlan + v1/v2 工作单；live 写授权 | `离线探针本次实测通过`（坏工作单 bridge 前 exit 5、help exit 0）+ `仅代码存在`（`cli.py:40232` 离线计划拒于 `_open_cli` 前）+ `有历史离线证据未重跑`（`probe_evidence/01,06`） | **白纸不能起图**（`draw-development-process.md:81`）；镜像/多人旋转/任意 T/弯 stub 随动等具名拒；离线 `--layout` 计划可读不可执行 |
| 6 | `bridge call --action <sch.*>` 原子写动作集 | 在已存在活页逐个放器件/导线/电源地旗/网标/文字、删图元、改位姿、改属性值、打 NC 叉 | bridge daemon + connector、目标 `pageUuid`、写白名单（默认仅 `test v4`）、create 档 `confirm:true` | `仅代码存在`（`boardwise bridge --help` 离线 exit 0 实测列出动作与参数，`docs/bridge.md` 行号逐项在 `probe_evidence/07`） | 逐动作原子守卫而非整组 after-proof；失败不自动回滚整组；SOP 禁用它拼新多页工程；`place_text` 无电气；宿主不拖旧线 |
| 7 | `PlanAttributeMove` / `sch.move_attribute` + `sch.set_component_attribute` | 挪已有 reference/value/net ATTR 的 x/y/rotation/alignMode、v2 控 `valueVisible`；改器件属性值 | 既有父图元与 ATTR 唯一身份（id/parent/key/value） | `仅代码存在`（`changeplan.py:631`、`docs/bridge.md:455,484`） | 不能新建文字/标签、不能清空网名、不能改 key/value（改值走 `set_component_attribute`）；`LcedaApplier` 拒 `attribute_moves` |
| 8 | 回读与原生验收组合：`sch.netlist` / `boardwise lceda netlist`（Protel2）+ `sch.component_pins`/`sch.geometry` + `export.render` + `boardwise lceda drc` | Gate 2 逐脚 Protel2 对拍与 Gate 3 原生文档渲染 PNG / 原生 DRC 证据 | 在线宿主；先 `sch.doc.save` 再关闭从磁盘重载；`pageUuid` 与身份核对；`draw lint` 另须 `--netlist` 等 sidecar | `历史真机已验（注明证据路径）`：`docs/draw-agent-assets.md:288-290`、`docs/handoff.md:36-39`（`evidence/lceda-cli-netlist/PCB1-ACCEPTANCE.md`、`evidence/lceda-cli-render/PCB1-ACCEPTANCE.md`、`evidence/lceda-cli-transport/MEDIUM-ACCEPTANCE.md`）；本批未重跑 | `doc.open` 只切标签不从磁盘重载；`export.screenshot` 视口缓存帧禁作证据；`lceda drc` exit 0 ≠ clean（26 warn 前科） |

## 3. Top 5 真实卡点（标明 用法/输入准备/真缺操作/实现故障候选）

| # | 卡点 | 分类（a 用法/反馈 · b 输入准备 · c 真缺受守卫操作） | 实测/源码铁证 |
| --- | --- | --- | --- |
| 1 | 空白 .eprj3 容器从零创建没有官方离线 CLI 子命令，SOP「官方 CLI 新建」未给确切命令；boardwise 也无离线工程骨架生成器 | a（手册口径失真/未写真实路径）+ b（createProject 依赖宿主 session 与离线/半离线模式） | 官方 app.js 命令树无 project create；open 对不存在路径在 openProject 抛 'database not exists'；dmt_Project.createProject 在 api-types.d.ts:2237 且 fileFormat 在线被忽略（:2212）。见 tool_matrix.json d1_official_open / d1_official_createProject_via_invoke。 |
| 2 | 离线 .esch2 页内器件/导线/标签/旗记录没有受守卫生成器：eprj3gen 只有 8 个后处理/审计函数，陌生题只能手写记录流 | c（真缺受守卫离线构件与导线写入 API；属工具侧真缺操作候选，禁止顺手自搓平行格式） | inspect 实测公开函数恰 8 个；render_esch2_text 对 records 输入抛 TypeError（probe_evidence/04）；手写不完整旗实测 sync-flags 与 audit-page 静默 checked=0（probe_evidence/02）。 |
| 3 | 活页受守卫 edit/ChangePlan 无通用「新增器件并自由连线 / 新增导线 / 新增旗或标签」op；LcedaApplier 又无公开 CLI 且只收 draw-module | c（真缺操作） | changeplan.py:142 SUPPORTED_KINDS 六值与 :943 闭键；add-component 限 decap-required-caps 且 --report+--lcsc 走 live 配方（cli.py:32801,35204,33030-33034）；insert 仅 rc-lowpass/divider；lcedaapply.py:2026-2032 只收 draw-module。bridge 原子 place_* 可拼装但无 moveblock 整组 proof。 |
| 4 | draw compile 辅助链对陌生题强依赖三件套与真机实测 SymbolProfile，且 compile ok=true 不等于 delivery.ok 或可读 | b（输入准备：电气事实/语义分岛/LCSC/实测 profile 都要先冻结并真机测量） | 本批 mcu_synthetic 与 rc_replay_t0 均 compile ok=true（exit 0）但 delivery.ok=false、status=unverified、visualReview=required、P44 全 unverified（probe_evidence/05）；丙校准 5 题亦 compile ok=True 但 delivery.ok=False（docs/verification/ref-calib-1226/decisions/ledger.md:13）；v4-facts --out-profiles 不重测文字几何（--help 实测）。 |
| 5 | 自检与传输链存在会误导子代理的假绿/假红：format validate 在本机 shell 直跑传输受阻、audit-page 内部 T 漏并假红与负 y 误报、draw lint 不传 netlist 时谓词 skipped 但 exit 0、Gate 2/3 离不开真机重载与原生 PNG | a（format validate 环境变量/重定向用法与 lint skipped 语义）+ b（完整 sidecar 与真机闭环前提）+ ⑦实现故障候选（audit-page 内部 T/负 y 比较，非 c 缺操作） | 官方 CLI 三轮探针真实超时/exit 1 CRLF/Start-Process 无输出原文（probe_evidence/08）；内部 T 正反例复现（probe_evidence/03）；draw lint 实测 skipped 4 项 exit 0（tool_matrix.json d4_draw_lint）。 |

## 4. 五能力域逐项盘点（每项含任务书要求的 6 个字段）

证据等级严格使用任务书四档枚举：`仅代码存在` / `离线探针本次实测通过` / `有历史离线证据未重跑` / `历史真机已验（注明证据路径）`。其中 `离线探针本次实测通过` 的 `probeOutcome` 明确写明是正向通过（pass）、按设计拒绝（refusal）还是缺陷复现（defect-reproduced），绝不混写。

### 1. 空白 .eprj3 工程与页骨架

| ID | 能力项 | 能否用现有工具做 | 证据等级 | 卡点分类 |
| --- | --- | --- | --- | --- |
| `d1_official_open` | 官方 lceda-pro.exe CLI open 打开工程或开裸编辑器（不是从零建空白 .eprj3） | partial（只能打开已存在工程或开无工程裸编辑器会话） | 仅代码存在 | a（手册/用法口径与官方真实命令树不符） |
| `d1_official_createProject_via_invoke` | 在编辑器内用 dmt_Project.createProject / dmt_Schematic.createSchematic / createSchematicPage 建工程与页 | online-via-invoke（须先有运行中的编辑器 session；非离线纯文件接口） | 仅代码存在 | b（需要宿主 session 与运行模式前提）+ a（手册未写明这条真实路径） |
| `d1_format_validate` | 官方 lceda-pro.exe format validate 离线格式校验闸 | yes（命令与离线校验器存在；本批 CLI 进程传输未取到成功回执，历史离线已验） | 有历史离线证据未重跑 | a（环境变量污染与 stdout 重定向用法未写入手册）+ b（严格 0W 需要 CANVAS 等完整源字段） |
| `d1_eprj3gen_create_capability` | eprj3gen 能否创建工程容器 / SCH 页 / 器件实例 / 引脚连接 / WIRE-LINE / 旗与标签 / TEXT / ATTR / 图框 | no（不能从零生成上述图元或容器；只做既有 .esch2 页的后处理、库块补齐、标签定位与 Gate 1 审计） | 离线探针本次实测通过 | c（真缺离线构件/导线/标签记录受守卫生成器） |
| `d1_ensure_flag_library_blocks` | 旗标库前缀块（SYMBOL/DEVICE）补齐 | partial（Python 模块函数可用，未接 CLI；块内容须调用方自带） | 离线探针本次实测通过 | b（输入准备：需要真实库块数据；离线禁联网拉库） |
| `d1_pageframe_sheet_attrs` | 图纸边框参数读取、标题栏禁地与 sheet attrs 合同 | partial（读取/计算已有页图框与标题栏矩形并做禁地检查，不生成图框 TABLE 内容） | 离线探针本次实测通过 | b（输入准备：需先有含 Width/Height 的 sheet 声明） |
| `d1_bridge_sch_doc_new` | bridge sch.doc.new / sch.doc.save / doc.delete_page / doc.rename 页生命周期动作 | online-only（在已打开工程的当前原理图下新建空白页等，非离线建容器） | 仅代码存在 | b（前提：已存在在线工程与原理图） |

#### `d1_official_open` 官方 lceda-pro.exe CLI open 打开工程或开裸编辑器（不是从零建空白 .eprj3）

- **能否用现有工具做**：partial（只能打开已存在工程或开无工程裸编辑器会话）
- **精确入口（CLI / Python API + 文件:行号）**：官方 CLI：`D:\lceda-pro\lceda-pro.exe open [--path <已存在工程路径>] [--headless]`（命令树与 input schema 在 `D:/lceda-pro/resources/app/app.js` 静态只读核实；`boardwise lceda` 未封装 `open`）。
- **必填输入合同**：`需先起一个非 'ELECTRON_RUN_AS_NODE=1' 污染的官方 CLI 调用环境（官方 'open' 本身会打开编辑器 session/窗口，受任务授权与 R1–R3 约束）`；`'path' 省略时开 bare editor；'path' 给 '.eprj3' 时该目录必须已含有效 'project.eprj3' 清单与清单声明的文档`
- **证据等级与实测结果**：等级 = **仅代码存在**；本次结果说明 = code-and-static-schema-verified (本次未运行 open，禁 GUI/session 写)。证据文件（相对本目录，均可直接打开复核）：`probe_evidence/07_bridge_and_official_actions.json`、`probe_evidence/08_official_cli_probes_and_incident.json`
- **已知拒绝或边界**：app.js openProject() 源码：路径不存在时走 `else throw new Error("database not exists")`；`.eprj3` 目录缺 `project.eprj3` 抛 `eprj3 格式错误: project.eprj3 丢失或无效`；清单声明文档不在磁盘抛 `该目录不是一个有效的 eprj3 工程…已拒绝打开`。官方 4.1.123 CLI 顶层命令树无 `project create`/`new`/`create` 子命令（仅有 open/activate/stop/doctor/ping/session/invoke/functions/doc/format 等）。
- **对「陌生题单个子代理从零画整图」的卡点**：SOP（docs/draw.md:67、draw-development-process.md:83）写「官方 lceda-pro CLI 新建独立 .eprj3」，但未给出任何建空白容器的命令，且官方 open 明确不能建不存在路径。陌生题子代理无法靠这条手册指令在离线凭空得到工程骨架。（分类：a（手册/用法口径与官方真实命令树不符））

#### `d1_official_createProject_via_invoke` 在编辑器内用 dmt_Project.createProject / dmt_Schematic.createSchematic / createSchematicPage 建工程与页

- **能否用现有工具做**：online-via-invoke（须先有运行中的编辑器 session；非离线纯文件接口）
- **精确入口（CLI / Python API + 文件:行号）**：官方编辑器扩展 API（经 lceda-pro invoke --session <id> --code <JS> 调用，_argv 形式见 src/boardwise/lceda_cli.py:519）：eda.dmt_Project.createProject(...)（api-types.d.ts:2237）、eda.dmt_Schematic.createSchematic(boardName?)（api-types.d.ts:2510）、eda.dmt_Schematic.createSchematicPage(schematicUuid)（api-types.d.ts:2543）。boardwise 侧无公开封装（bridge 无 project.create，lceda_cli.py 封闭只读）。
- **必填输入合同**：`已运行的宿主与官方 CLI session id（lceda-pro open 获得）`；`createProject 的 projectFriendlyName；可选 teamUuid/folderUuid/description/collaborationMode/fileFormat`；`注意 fileFormat 默认 EPRJ3 仅在客户端半离线/全离线模式生效，在线环境忽略（api-types.d.ts:2212）`；`createSchematicPage 为 @beta，工程树异步，必须 dmt_Project.waitForReady() 后回读核对（api-types.d.ts:2514-2517）`
- **证据等级与实测结果**：等级 = **仅代码存在**；本次结果说明 = type-declaration-only (本次禁 bridge/GUI/联网，未在线调用)。证据文件（相对本目录，均可直接打开复核）：`probe_evidence/07_bridge_and_official_actions.json`
- **已知拒绝或边界**：createSchematic 不指定 boardName 返回游离原理图且自带图页 p1（api-types.d.ts:2496）；docs/api-survey.md:95 历史记录 createSchematic 在空白工程曾返回空（历史测量），可靠性需在线回读确认。
- **对「陌生题单个子代理从零画整图」的卡点**：需要在线 session 与 invoke 授权，不能作为纯离线白纸容器生成器；boardwise 没有把它包成受守卫的项目初始化工具。（分类：b（需要宿主 session 与运行模式前提）+ a（手册未写明这条真实路径））

#### `d1_format_validate` 官方 lceda-pro.exe format validate 离线格式校验闸

- **能否用现有工具做**：yes（命令与离线校验器存在；本批 CLI 进程传输未取到成功回执，历史离线已验）
- **精确入口（CLI / Python API + 文件:行号）**：官方 CLI：lceda-pro.exe format validate --file <abs.esch2> --json（schema 另支持 lenient=false、noSchema=false、maxProblems，在 D:/lceda-pro/resources/app/app.js format validate 定义中核实；手册 docs/draw.md:73 只写了 --file <abs> 未写 --json）。纯离线本地校验（cli-node.js 调 assets/pro-api/0.3.98.91987859/cli.js），不需编辑器 session。
- **必填输入合同**：`完整 eprj3 记录流文本文件（可多 DOCHEAD）`；`Medium 完整性正常标签可执行环境`；`本机 DSH shell 须先去掉继承的 ELECTRON_RUN_AS_NODE=1（app.js JW 谓词要求 !NTe(env)）`；`按丙校准 ledger.md:9 须用 PowerShell Start-Process 文件重定向，Python Popen 管道本机只回 CRLF/超时`；`要过严格 0E/0W 还需源文件含 CANVAS 伴随字段（否则 COMPANION_MISSING warning）`
- **证据等级与实测结果**：等级 = **有历史离线证据未重跑**；本次结果说明 = historical-offline-pass (0E/1W on 17 ref pages; badge 0E/0W per release doc); this-batch-blocked-transport (3 timeouts 20s + 4 exit1 CRLF + 3 Start-Process 0.3-0.4s no output)。证据文件（相对本目录，均可直接打开复核）：`probe_evidence/08_official_cli_probes_and_incident.json`
- **已知拒绝或边界**：丙校准 17/17 为 ok=true, error=0, warning=1（COMPANION_MISSING 缺 CANVAS）+ info=1（REF_UNVERIFIABLE），严格 0E/0W 未过（docs/verification/ref-calib-1226/REPORT.md:12,148；metrics/official_format_validate.json）；徽章三页历史 0E/0W（docs/releases/v0.6.9-rc.2-verification.md:68）。本批 shell 虽为 Medium（S-1-16-8192），仍受 ELECTRON_RUN_AS_NODE 继承与 GUI 子系统 stdout 捕获问题阻塞；未硬绕 Low 标签、未改 ACL。
- **对「陌生题单个子代理从零画整图」的卡点**：子代理照 docs/draw.md:73 在 DSH shell 里直接跑 lceda-pro.exe format validate --file 会超时或拿到 CRLF/exit 1，误判为文件格式错或工具坏，浪费多轮重试。（分类：a（环境变量污染与 stdout 重定向用法未写入手册）+ b（严格 0W 需要 CANVAS 等完整源字段））

#### `d1_eprj3gen_create_capability` eprj3gen 能否创建工程容器 / SCH 页 / 器件实例 / 引脚连接 / WIRE-LINE / 旗与标签 / TEXT / ATTR / 图框

- **能否用现有工具做**：no（不能从零生成上述图元或容器；只做既有 .esch2 页的后处理、库块补齐、标签定位与 Gate 1 审计）
- **精确入口（CLI / Python API + 文件:行号）**：src/boardwise/engines/eprj3gen.py（模块 docstring :1 自述 Offline post-processing and Gate-1 self-audit；公开函数行号：render_esch2_text:264, sync_flag_name_attr:354, audit_grid5:571, snap_to_grid5:599, ensure_flag_library_blocks:714, conservative_text_box:889, plan_label_placement:1196, audit_esch2_page:1813）。
- **必填输入合同**：`输入必须是已存在的 .esch2 记录流文本（或解析后的 page）或调用方自带的前缀库文档块/标签请求`；`sync-flags/snap-grid 输出新记录流经 payload['text'] 由 render_esch2_text 取回`
- **证据等级与实测结果**：等级 = **离线探针本次实测通过**；本次结果说明 = pass-and-contract-verified: inspect 列出公开函数恰 8 个（零 builder/placer/wire/attr creator）；render_esch2_text({'records':[1]}) 实测抛 TypeError。证据文件（相对本目录，均可直接打开复核）：`probe_evidence/04_eprj3_apis_and_preview.json`
- **已知拒绝或边界**：render_esch2_text 只从 payload['text'] 取回 _emit 已序列化文本（records 输入抛 TypeError: payload does not carry serialized .esch2 text...）。模块不建 .eprj3 目录/project.eprj3，不写 COMPONENT/WIRE/LINE 新几何，不创建 NET/旗 ATTR 新电气对象，不改 parentId/网名（只把旗 Name ATTR 的 x/y/align 写成绝对坐标或把已有坐标吸附到 5）。docs/verification/d1-eprj3-gen/API.md 明确「不读写工程容器」。
- **对「陌生题单个子代理从零画整图」的卡点**：陌生题 Agent 若只有「器件+坐标+旋转+导线折点」意图，没有任何 boardwise 离线受守卫函数替他生成 COMPONENT/WIRE/LINE/ATTR 记录，只能手写 <meta>||<body>| 行（踩手搓序列化红线风险）。（分类：c（真缺离线构件/导线/标签记录受守卫生成器））

#### `d1_ensure_flag_library_blocks` 旗标库前缀块（SYMBOL/DEVICE）补齐

- **能否用现有工具做**：partial（Python 模块函数可用，未接 CLI；块内容须调用方自带）
- **精确入口（CLI / Python API + 文件:行号）**：Python API：boardwise.engines.eprj3gen.ensure_flag_library_blocks(prefix_docs, page, flag_blocks)（src/boardwise/engines/eprj3gen.py:714）；无 draw eprj3 子命令（boardwise draw eprj3 --help 实测仅 audit-page/grid-audit/sync-flags/snap-grid）。
- **必填输入合同**：`prefix_docs：已有前缀库文档列表`；`page：目标页文本或记录`；`flag_blocks：按调用方真实库文档准备的旗标符号映射（含 GND/Power SYMBOL/DEVICE 块）`
- **证据等级与实测结果**：等级 = **离线探针本次实测通过**；本次结果说明 = probe-executed (minimal empty prefix/no blocks receipt recorded in 04 json)。证据文件（相对本目录，均可直接打开复核）：`probe_evidence/04_eprj3_apis_and_preview.json`、`probe_evidence/01_cli_help_contracts.json`
- **已知拒绝或边界**：报 missing-library-block / library-block-conflict（模块 docstring 与 API.md）；不能自己从 LCSC/网络拉旗标库定义。
- **对「陌生题单个子代理从零画整图」的卡点**：陌生题离线时 Agent 手里必须有真实旗标 SYMBOL/DEVICE 文档块来源（既有库缓存或导出文件），否则 format validate 的 Symbol/Device 引用无法解析或旗形不对。（分类：b（输入准备：需要真实库块数据；离线禁联网拉库））

#### `d1_pageframe_sheet_attrs` 图纸边框参数读取、标题栏禁地与 sheet attrs 合同

- **能否用现有工具做**：partial（读取/计算已有页图框与标题栏矩形并做禁地检查，不生成图框 TABLE 内容）
- **精确入口（CLI / Python API + 文件:行号）**：boardwise.core.pageframe.page_box_from_sheet_attrs / title_block_from_sheet_attrs（src/boardwise/core/pageframe.py:401）；draw eprj3 audit-page --sheet-attrs <json>（eprj3gen.py:1813）。
- **必填输入合同**：`SCH_PAGE 上 parentId 为空的 sheet ATTR：Width、Height（必需数值）、Border、Blade Width、Title Block、Title Block Position`；`若走 --sheet-attrs JSON 则传该映射`
- **证据等级与实测结果**：等级 = **离线探针本次实测通过**；本次结果说明 = offline-probe-observed: audit-page summary.sheet={width:1200,height:700,status:'declared',titleBlockBox:[490,10,1190,190],titleBlockChecked:true}；标题栏禁地实测拦下 title-block-intrusion。证据文件（相对本目录，均可直接打开复核）：`probe_evidence/03_eprj3_audit_and_t_junction.json`
- **已知拒绝或边界**：缺 Width/Height 不默认 A4（status 非 declared 或审计拒）；标题栏矩形按 700×180 TABLE 体系（draw-development-process.md:216），不是老 320×100；坐标口径受 record y 正负影响（见 d4_audit_page 负 y 问题）。
- **对「陌生题单个子代理从零画整图」的卡点**：手写 .esch2 必须自己保证 sheet ATTR 类型/数值合法；图框视觉外框/TABLE 属性由页记录携带，eprj3gen 不会替陌生题创建完整原生图框表。（分类：b（输入准备：需先有含 Width/Height 的 sheet 声明））

#### `d1_bridge_sch_doc_new` bridge sch.doc.new / sch.doc.save / doc.delete_page / doc.rename 页生命周期动作

- **能否用现有工具做**：online-only（在已打开工程的当前原理图下新建空白页等，非离线建容器）
- **精确入口（CLI / Python API + 文件:行号）**：bridge 动作：`sch.doc.new`（risk=create，docs/bridge.md:457，行号见 07 json）、`sch.doc.save`（docs/bridge.md:485）、`doc.delete_page`（risk=create，docs/bridge.md:488）、`doc.rename`（docs/bridge.md:495）。CLI：`boardwise bridge call --action sch.doc.new --params '{"name":"...","confirm":true}'`（只核对目录，本批未执行写）。
- **必填输入合同**：`bridge daemon + connector 在线`；`当前焦点/目标工程与原理图已打开`；`create 档必须 params.confirm=true（否则 daemon CONFIRMATION_REQUIRED）`；`写工程须在 daemon 写白名单（默认仅 'test v4'）且过 R1–R3 工程/页身份核对`
- **证据等级与实测结果**：等级 = **仅代码存在**；本次结果说明 = help-and-catalog-verified (no live write executed)。证据文件（相对本目录，均可直接打开复核）：`probe_evidence/01_cli_help_contracts.json`、`probe_evidence/07_bridge_and_official_actions.json`
- **已知拒绝或边界**：sch.doc.new 内部用 getCurrentSchematicInfo + createSchematicPage（tasks/016-review-to-local-edit.md:290），不能在没有原理图的新工程上凭空建原理图；宿主忽略页名（draw apply --help 引坑 24），身份以 pageUuid 为准。doc.delete_page 受「删页须人决定」口径与 confirm 双闸，宿主拒删最后页。
- **对「陌生题单个子代理从零画整图」的卡点**：新建活页仍要求已有一个存在的工程与原理图容器；不能把陌生题直接落到新离线目录。（分类：b（前提：已存在在线工程与原理图））

### 2. 从电气事实到离线放置

| ID | 能力项 | 能否用现有工具做 | 证据等级 | 卡点分类 |
| --- | --- | --- | --- | --- |
| `d2_eprj3gen_coords_to_esch2` | 给 eprj3gen 一组器件+坐标+旋转+导线折点生成 .esch2 | no（只做同步/规范化/审计，不做坐标→图元生成） | 离线探针本次实测通过 | c（真缺受守卫的离线元件/导线/标签写入器） |
| `d2_draw_compile` | boardwise draw compile 离线草稿编译 | yes（离线生成 LayoutPlan 与 SVG 候选草稿；不碰编辑器、不等于交付） | 离线探针本次实测通过 | b（输入准备：三件套与实测 SymbolProfile）+ a（--json/--out 父目录需预建） |
| `d2_symbolprofile_offline_sources` | 无真机时 SymbolProfile 的离线来源与校准边界 | partial（有现成测试/历史 profile 可读，但对陌生器件等于未校准替身，禁落真机） | 离线探针本次实测通过 | b（输入准备：真机实测 profile 与库几何） |
| `d2_preflight_plan_apply` | 受控辅助编译落图链 draw preflight → draw plan → draw apply（bridge） | partial（已实现的受守卫落图链，但只针对编译产出的 draw-module 计划与满足守卫的目标页，非陌生题泛化保证） | 仅代码存在 | b（依赖可编译草稿与活页 preflight/图幅/census） |
| `d2_propose_islands_v4facts_explain` | 意图/源事实辅助入口：draw propose、draw islands propose/apply、draw v4-facts、draw explain | partial（辅助生成或查询输入，不替 Agent 决定功能拓扑，不落画布） | 仅代码存在 | b（输入准备） |

#### `d2_eprj3gen_coords_to_esch2` 给 eprj3gen 一组器件+坐标+旋转+导线折点生成 .esch2

- **能否用现有工具做**：no（只做同步/规范化/审计，不做坐标→图元生成）
- **精确入口（CLI / Python API + 文件:行号）**：同 d1_eprj3gen_create_capability：src/boardwise/engines/eprj3gen.py:1-1813（8 个公开函数签名与 docstring 已逐一核对）。
- **必填输入合同**：`sync_flag_name_attr(page, flag_table?, overrides?)、snap_to_grid5(page)、audit_grid5(page) 只接受既有页文本/records`；`plan_label_placement(requests, wires=..., bodies=..., ...) 只算标签文本坐标不落 ATTR 到页（返回 boardwise.eprj3LabelPlan/1 建议 placements，需调用方自己写回）`
- **证据等级与实测结果**：等级 = **离线探针本次实测通过**；本次结果说明 = pass: plan_label_placement 正常入参实测返回 status='placed'（id='label-0', text='SIG1', x=200, y=305, align='RIGHT_BOTTOM', box=[183.708928,305,200,315]），返回独立 JSON 建议不改 page 文本；空 text 负控返回 label-unplaceable reason='empty-label-text'；render_esch2_text 对 records 输入抛 TypeError。证据文件（相对本目录，均可直接打开复核）：`probe_evidence/04_eprj3_apis_and_preview.json`
- **已知拒绝或边界**：plan_label_placement 的 wires 参数若传裸点表会被 _normalize_wires 跳过（本批第一次传裸元组时 summary.wires=0，后按 docstring 读明 obstacle 需 {'id','segments'|'points'} 映射）；labels 结果不是 .esch2 ATTR 行。
- **对「陌生题单个子代理从零画整图」的卡点**：所有器件/WIRE/LINE/NET ATTR 的 x/y/rotation/partId/parentId/Symbol/Device 绑定都要 Agent 自己拼成 .esch2 记录——这是「手摆全图线段坐标生成器/手搓底层序列化」红线边缘，也是今天白纸离线最硬的工具断层。（分类：c（真缺受守卫的离线元件/导线/标签写入器））

#### `d2_draw_compile` boardwise draw compile 离线草稿编译

- **能否用现有工具做**：yes（离线生成 LayoutPlan 与 SVG 候选草稿；不碰编辑器、不等于交付）
- **精确入口（CLI / Python API + 文件:行号）**：CLI：`boardwise draw compile --circuit <CircuitSpec.json> --presentation <PresentationSpec.json> --profiles <profiles.json> [--page-box X0,Y0,X1,Y1] [--preflight <preflight.json>] [--out DIR] [--json PATH]`（--help 实测 exit 0）。数据类：CircuitSpec（src/boardwise/core/circuitspec.py:172）、PresentationSpec（src/boardwise/core/presentationspec.py:435）、SymbolProfile（src/boardwise/core/symbolprofile.py:236）。
- **必填输入合同**：`CircuitSpec：器件、网、NC、连接等电气事实（不塞分岛语义）`；`PresentationSpec：modules/parts/core/role/islands/mainPaths/branchOrder 等表达语义`；`SymbolProfile book：{"profiles":[...]}、裸 list 或 symbolRef->profile 映射；电路引用的每个 symbol 都要有 profile`；`--out 目录与 --json 的父目录必须已存在（draw compile 不自建输出目录）`；`可选 --page-box（诊断用）或 --preflight（活页实测图幅；显式 --page-box 须与其一致）`
- **证据等级与实测结果**：等级 = **离线探针本次实测通过**；本次结果说明 = pass-with-draft-boundary: mcu_synthetic exit 0 ok=true candidates=1 route=automatic delivery.ok=false status=unverified visualReview=required；rc_replay_t0 exit 0 ok=true candidates=1 delivery.ok=false；未预建 --json 父目录两例均 exit 5 并给明确 stderr。证据文件（相对本目录，均可直接打开复核）：`probe_evidence/05_draw_compile_offline.json`
- **已知拒绝或边界**：compile ok=true 只说明产生合法候选（--help 与 delivery.boundary 原文）；scope 本次均为 single-module，P44 的 P1–P4 全部 unverified；编译拒绝或 recovery.route='agent-adjusted' 时须按 SOP 转主链或如实报受阻，禁改规格硬凑或扩编译器（AGENTS.md:24）。
- **对「陌生题单个子代理从零画整图」的卡点**：陌生题自然语言没有现成 CircuitSpec/PresentationSpec/SymbolProfile：Agent 要自己完成选型、脚号/极性核对、语义分岛与 profile 来源准备；即使 compile ok=true 也只是未验收草稿。（分类：b（输入准备：三件套与实测 SymbolProfile）+ a（--json/--out 父目录需预建））

#### `d2_symbolprofile_offline_sources` 无真机时 SymbolProfile 的离线来源与校准边界

- **能否用现有工具做**：partial（有现成测试/历史 profile 可读，但对陌生器件等于未校准替身，禁落真机）
- **精确入口（CLI / Python API + 文件:行号）**：只读文件清单（实测存在）：tests/fixtures/mcu_synthetic/profiles.json、tests/fixtures/doorlock-group-assembler/profiles.json、tests/fixtures/rc_replay/inputs/profiles.json、docs/verification/d2-p07-native/inputs/profiles.json、docs/verification/parity-isolated-opto-1223/inputs/profiles.json、docs/verification/pwr-vcc-profiles-1222/pwr_vcc_measured_profiles.json。辅助 CLI：`boardwise draw v4-facts --file <.eprj3> --profiles <已有book> --out-profiles <out.json>`（--help 实测）。渲染辅助：`render_symbol_svg`（src/boardwise/engines/svgpreview.py:395，只画 SVG 预览不产 profile）。
- **必填输入合同**：`v4-facts --out-profiles 必须同时给 --profiles（已有 profile book），原文：requires --profiles; does not re-measure text geometry`；`正式落图 profile 按 SOP 须在真机经 sch.component_pins/getAllPins/bboxIds 实测并做方向一致性核对`
- **证据等级与实测结果**：等级 = **离线探针本次实测通过**；本次结果说明 = help-and-file-inventory-verified (offline profiles listed with sizes; v4-facts --help exit 0 verified)。证据文件（相对本目录，均可直接打开复核）：`probe_evidence/05_draw_compile_offline.json`、`probe_evidence/01_cli_help_contracts.json`
- **已知拒绝或边界**：.agents/skills/boardwise-draw/SKILL.md:355 明写 `--profiles` 必须先在真机上量过，不许拿没量过的 profile 落图；docs/draw-development-process.md:181 要求借用/继承 profile 标为未校准替身、禁拿替身落真机。v4-facts 的 --out-presentation 也只是 page-grouped seed 而非功能分岛（--help 实测）。
- **对「陌生题单个子代理从零画整图」的卡点**：陌生题要用新器件时，离线没有合法途径凭空「算」出原生文字锚、脚尖方向与本体实测盒；要真机测 profile 又得先有一个能放器件的活页环境（与「纯离线先出图」前提互相牵制）。（分类：b（输入准备：真机实测 profile 与库几何））

#### `d2_preflight_plan_apply` 受控辅助编译落图链 draw preflight → draw plan → draw apply（bridge）

- **能否用现有工具做**：partial（已实现的受守卫落图链，但只针对编译产出的 draw-module 计划与满足守卫的目标页，非陌生题泛化保证）
- **精确入口（CLI / Python API + 文件:行号）**：CLI：`boardwise draw preflight` → `boardwise draw plan --circuit ... --presentation ... --profiles ... [--layout <PageLayoutPlan>] [--lcsc R1=C25744] [--page UUID]` → `boardwise draw apply <plan.json> (--page UUID | --new-page) [--expect-census SHA256] [--circuit ... --presentation ... --profiles ...]`（三者 --help 本次实测 exit 0）。
- **必填输入合同**：`draw plan 必填 --circuit/--presentation/--profiles；缺 LCSC 的件须逐个 --lcsc <ref>=<C号>（否则拒）；缺 value 用 --value`；`绑定 --page/--project 时活读 census、位号池与 findings baseline；离线不绑页时 apply 要求新页或 --expect-census`；`draw apply 前过 spec/layout/profile 摘要、图幅（live 读不到真实 Width/Height 时手工 --page-box 也不能放行）、census 与标题栏守卫`；`draw apply 只收 draw-module 计划（--help 原文：Land one draw-module plan）`
- **证据等级与实测结果**：等级 = **仅代码存在**；本次结果说明 = help-contract-verified (no live apply executed)。证据文件（相对本目录，均可直接打开复核）：`probe_evidence/01_cli_help_contracts.json`
- **已知拒绝或边界**：draw apply 流程：守卫→postconditions（满足则 already_applied 零写）→parts→pin readback 对 dx/dy（不符不画线）→wires→rail flags→netlist 与 canvas 双回验→review findings 分级（ERROR 阻 save）→save→export.render（--help 原文）。守卫汇总函数在 src/boardwise/engines/drawapply.py:5448（未绑页 census 时 apply 要求目标页为 fresh page）。辅助链定位受 AGENTS.md:24 与 boardwise-draw §8 约束。
- **对「陌生题单个子代理从零画整图」的卡点**：这是「已有可编译草稿 + 活页目标」的落图通道，不是「Agent 自由摆一组器件+折点直接落图」的通道；陌生题若 compile 拒图或 recovery.route='agent-adjusted'，该链不能直接承接任意手摆意图。（分类：b（依赖可编译草稿与活页 preflight/图幅/census））

#### `d2_propose_islands_v4facts_explain` 意图/源事实辅助入口：draw propose、draw islands propose/apply、draw v4-facts、draw explain

- **能否用现有工具做**：partial（辅助生成或查询输入，不替 Agent 决定功能拓扑，不落画布）
- **精确入口（CLI / Python API + 文件:行号）**：CLI：`boardwise draw propose --intent <design-intent.json> [--circuit <CircuitSpec.json>]`；`boardwise draw islands propose|apply`；`boardwise draw v4-facts --file <.eprj3目录或index>`；`boardwise draw explain`（离线 --summary/--net/--part/--from/--to，docs/draw-agent-assets.md:162-163）。
- **必填输入合同**：`propose：DesignIntent 合同 JSON（必填 --intent）`；`v4-facts：已存在的 .eprj3 文件夹工程（不是自然语言输入，也不是从零写工程）`；`explain：已有网表/事实源`
- **证据等级与实测结果**：等级 = **仅代码存在**；本次结果说明 = help-verified for propose and v4-facts (exit 0); code-only for islands/explain from assets table。证据文件（相对本目录，均可直接打开复核）：`probe_evidence/01_cli_help_contracts.json`
- **已知拒绝或边界**：propose 对 unmapped kind、core 冲突、role 表定不了的 flow 方向留空并点名（--help 原文）；v4-facts seed 不是功能分岛（draw-agent-assets.md:163）；explain 的 unknown/unproven 不得改写成已连通。
- **对「陌生题单个子代理从零画整图」的卡点**：它们把「已有输入」整理成草稿/证据，不能把一句自然语言需求直接变成已校准电路和坐标。（分类：b（输入准备））

### 3. 活页/受守卫放置通道与官方 CLI 分工

| ID | 能力项 | 能否用现有工具做 | 证据等级 | 卡点分类 |
| --- | --- | --- | --- | --- |
| `d3_bridge_atomic_write_actions` | bridge 动作目录中的原理图创建/删除/移动/导线/旗标/标签/属性动作（原始原子层） | online-yes-at-atomic-level（bridge 层确有这些原子写动作；本批只读核对目录，未执行任何写） | 仅代码存在 | b（需在线 daemon/connector 与授权）+ a（原始原子动作可用但不受 agent-adjusted 整组执行合同保护） |
| `d3_edit_changeplan_kinds` | edit plan / edit apply 的 ChangePlan 类型与「已有页受守卫新增器件并连线」是否支持 | partial-only-narrow-recipes（不支持通用任意新件自由连线；只有窄修复/模板/移动/值修改） | 离线探针本次实测通过 | c（真缺通用 place_component/add_wire 的 ChangePlan kind 与受守卫 planner/apply 执行器） |
| `d3_lcedaapply` | LcedaApplier（lcedaapply.py）支持执行哪些 op、能否落地新图 | partial-internal-api（内部 API 能经官方 invoke 放 draw-module 的件/线/旗/标签；无公开 CLI，不支持属性/值写与任意 op） | 仅代码存在 | c（真缺公开受守卫 CLI 入口与通用新增/属性 op 覆盖） |
| `d3_official_lceda_cli_and_invoke_division` | 官方 LCEDA CLI（boardwise lceda 或外部官方 CLI）能否放原理图图元、与 bridge 分工 | boardwise-lceda-readonly-no / official-raw-invoke-capable-but-unwrapped | 仅代码存在 | a（boardwise 命名容易让人把官方原生 invoke 能力与 boardwise lceda 只读封装混淆；分工在源码清晰但手册入口易误读） |

#### `d3_bridge_atomic_write_actions` bridge 动作目录中的原理图创建/删除/移动/导线/旗标/标签/属性动作（原始原子层）

- **能否用现有工具做**：online-yes-at-atomic-level（bridge 层确有这些原子写动作；本批只读核对目录，未执行任何写）
- **精确入口（CLI / Python API + 文件:行号）**：调用入口：`boardwise bridge call --action <action> --params <JSON>`（bw_bridge --help 实测 exit 0：Call one connector action directly; --action NAME [--params JSON]）或 BridgeClient。精确动作与参数（docs/bridge.md 行号见 07 json）：
- 新建页：`sch.doc.new`（name, confirm，risk=create）
- 放器件：`sch.place_component`（lcsc | deviceUuid+libraryUuid | keyword，x, y, rotation, mirror, designator, pageUuid, timeoutMs）
- 放导线：`sch.place_wire`（points [[x,y]..], net, pageUuid）
- 放电源/地旗：`sch.place_power`（kind, net, x, y, rotation, mirror, pageUuid）
- 放网络标签：`sch.place_netlabel`（x, y, net, pageUuid, timeoutMs；V4 createNetLabel）
- 放装饰文字：`sch.place_text`（content, x, y, rotation, color, fontSize, pageUuid；decorative:true 无电气连接）
- 放 I/O 口：`sch.place_netport`（direction, net, x, y, rotation, mirror, pageUuid；SOP 禁用于信号命名）
- CBB 块实例：`sch.place_cbb` / `sch.place_project_cbb`（窄合同多守卫）
- 删除图元：`sch.delete_primitives`（pageUuid, primitiveIds；覆盖 component/wire/text/pin，ATTR 不能按 id 寻址删除）
- 位姿修改：`sch.modify_primitive`（pageUuid, primitiveId, x/y/rotation/mirror≥1；只写位姿，wire 无 pose 被拒）
- 移 ATTR：`sch.move_attribute`（pageUuid, primitiveId, parentPrimitiveId, expectedKey, expectedValue, x/y/rotation/alignMode/valueVisible≥1）
- 改器件属性值：`sch.set_component_attribute`（primitiveId, attributes, key, value, pageUuid）
- 打/消 NC 叉：`sch.set_pin_no_connected`（pageUuid, parentPrimitiveId, primitiveId, expectedPinNumber, noConnected[, expectedNoConnected]）
- 保存：`sch.doc.save`。
- **必填输入合同**：`bridge daemon（默认 127.0.0.1:61190）与编辑器 connector 扩展在线`；`写前 R1 核 doc.list/sys.identity/pageUuid，写白名单默认仅 'test v4'（BOARDWISE_WRITE_PROJECTS 可显式加）`；`create/dangerous 档必须 params.confirm=true（src/boardwise/bridge/protocol.py:225 起说明）`；`place_component 首次可能超 30s 后仍落地（landedAnyway 三态，不可盲重试）；place_netlabel 8s 超时三态；place_wire 回读对 V4 合并/延伸有严格 net+path 核对`
- **证据等级与实测结果**：等级 = **仅代码存在**；本次结果说明 = bridge --help catalog verified offline (exit 0); zero write calls executed。证据文件（相对本目录，均可直接打开复核）：`probe_evidence/07_bridge_and_official_actions.json`、`probe_evidence/01_cli_help_contracts.json`
- **已知拒绝或边界**：宿主不会替移动件拖旧导线（sch.modify_primitive 只写位姿，docs/draw-agent-assets.md:160）。sch.place_text 只是装饰文字不是网络标签（docs/bridge.md:463,165）。createNetLabel 离脚会被宿主补 stub 导线（docs/draw-development-process.md:340）。`sys.set_document_source` 虽在目录但是 risk=dangerous 的 RECON ONLY 整页源替换（docs/bridge.md:438），受 SOP 禁手搓/危险写约束，不是常规画图通道。
- **对「陌生题单个子代理从零画整图」的卡点**：对「已有 page 上受守卫新增一个器件并连线」的结论（分层回答）：原始 bridge 原子动作能做（place_component + place_wire），每个动作自带单次写后回读与页/身份守卫；但 bridge call 逐动作拼装没有 moveblock 的跨件整组 after-proof、没有整组逐脚 netlist identity 后置证明、失败时已落器件不会自动原子回滚（只能手工 delete_primitives 清理），且 docs/draw.md:67 明确禁止用逐件画布放置 API 拼装新多页工程。（分类：b（需在线 daemon/connector 与授权）+ a（原始原子动作可用但不受 agent-adjusted 整组执行合同保护））

#### `d3_edit_changeplan_kinds` edit plan / edit apply 的 ChangePlan 类型与「已有页受守卫新增器件并连线」是否支持

- **能否用现有工具做**：partial-only-narrow-recipes（不支持通用任意新件自由连线；只有窄修复/模板/移动/值修改）
- **精确入口（CLI / Python API + 文件:行号）**：核心文件：src/boardwise/core/changeplan.py（SUPPORTED_KINDS 在 :142，PlanChange 在 :769，ChangePlan 在 :221）；src/boardwise/cli.py（_cmd_edit_plan:33023, REPAIRABLE_RULES:32801, edit apply 分派:40322）。
- **必填输入合同**：`SUPPORTED_KINDS 只有 6 个 change.kind：component-value、add-component、patch-pin、insert-subcircuit、move-block、draw-module（changeplan.py:142-148）`；`不存在 place / place_component / place_wire / add_wire / flag / attribute（作为 PlanChange.kind）类型——注意 PlanAttributeMove 是 change.attribute_moves 行结构（changeplan.py:630），不是独立的 attribute kind，且只能移已有 ATTR`；`封闭键白名单：target/change/connection 的允许键由 _TARGET_KEYS/_CHANGE_KEYS/_CONNECTION_KEYS 钉死（如 add-component 的 change 键只有 kind, part, connections, recipeSource，changeplan.py:943），塞额外自由字段会被 _check_keys 拒`
- **证据等级与实测结果**：等级 = **离线探针本次实测通过**；本次结果说明 = offline guard probes executed: edit plan bare exit 2 (nothing to plan from)；edit plan --move --work-order <bad.json> exit 5 在 _open_cli 前拒（BOARDWISE_NO_AUTO_DAEMON=1 下无 daemon）；--help 19 项全部 exit 0。证据文件（相对本目录，均可直接打开复核）：`probe_evidence/06_edit_changeplan_lcedaapply.json`、`probe_evidence/01_cli_help_contracts.json`
- **已知拒绝或边界**：各 kind 的真实能力边界：
1) component-value：--file 离线重跑 param-value-mpn-match 可产计划（唯一纯离线 --file 入口），只改既有器件 Value（cli.py:33028-33029, --direction 只接受 value，mpn 被拒）。
2) add-component：只服务 decap-required-caps（REPAIRABLE_RULES 映射 cli.py:32801），必须 --report <report.json> + --lcsc <C号>（--help 与 cli.py:35204 强制 kind==add-component）；落点、位号池、连接方式全部来自 live 页（cli.py:33030-33034），不能由 Agent 指定任意 x/y 摆一个任意器件。走 _edit_apply_add_flow（cli.py:40322），apply 后 live 重导出并重跑规则。
3) patch-pin：只服务 conn-nc-and-must-connect（cli.py:32806），--report + --pin 选脚；改既有脚的网络连接（CONNECTION_KINDS = label/power-flag/wire），走 _edit_apply_patch_pin_flow。
4) insert-subcircuit：--insert 只接受 rc-lowpass（串联 R + 对地并 C，需 --pin 拆既有线）与 divider（两电阻对地分压，需 --net 既有导线顶点锚）两个模板，值与 LCSC 须显式给，全走 live 页规划（cli.py:33035-33039,34351），走 _edit_apply_insert_flow。
5) move-block：既有件移动/窄旋转，走 _edit_apply_move_flow 与 moveblock after-proof。
6) draw-module：由 draw plan 产出、由 draw apply 执行（edit apply 的 if/elif 分派没有 DRAW_MODULE_KIND 分支，落到 _edit_apply_flow；draw-module 正规入口是 boardwise draw apply）。
- **对「陌生题单个子代理从零画整图」的卡点**：「在已有活页用 edit plan/edit apply 受守卫地随意新增一个指定器件并连到指定网」当前确实缺通用 op（c）。子代理不能用 `edit plan --lcsc ...` 直接按自定义坐标放任意件——`--lcsc` 只在 `--report`/`--insert` 修复上下文消费，单独传会因 nothing to plan from exit 2。（分类：c（真缺通用 place_component/add_wire 的 ChangePlan kind 与受守卫 planner/apply 执行器））

#### `d3_lcedaapply` LcedaApplier（lcedaapply.py）支持执行哪些 op、能否落地新图

- **能否用现有工具做**：partial-internal-api（内部 API 能经官方 invoke 放 draw-module 的件/线/旗/标签；无公开 CLI，不支持属性/值写与任意 op）
- **精确入口（CLI / Python API + 文件:行号）**：Python API：boardwise.engines.lcedaapply.LcedaApplier(cli_path, session, expected_project_uuid=..., expected_page_uuid=..., runner=None, timeout_ms=60000)（src/boardwise/engines/lcedaapply.py:1520）及其 execute_plan(plan, save=False, labels=())（:1847）、build_source/validate_params（:1117）。
- **必填输入合同**：`仅接受 change.kind == 'draw-module'（lcedaapply.py:2026-2032，其它抛 UNSUPPORTED_PLAN_KIND）`；`每个 PlanDrawPart 须含 spec_id、designator、pins(dx/dy)、device_uuid+library_uuid 或 lcsc、x/y/rotation（_check_plan lcedaapply.py:2143-2182）`；`不接受 attribute_moves（:2035-2041 抛 LcedaApplyNotImplemented）；part.value_key 非空或 value_visible=False 也拒（:2049-2060）`；`label 需调用方额外以 {'net','x','y'} 序列显式传给 labels 参数（execute_plan docstring 说明计划本身不带 label 行）`；`调用方显式给 cli_path、session、expected_project_uuid、expected_page_uuid；不自动选择 session/page`
- **证据等级与实测结果**：等级 = **仅代码存在**；本次结果说明 = source-verified (no live execution; LcedaApplier never spawned official invoke in this batch)。证据文件（相对本目录，均可直接打开复核）：`probe_evidence/06_edit_changeplan_lcedaapply.json`
- **已知拒绝或边界**：封闭动作集 WRITE_ACTIONS 只有 sch.place_component、sch.place_wire、sch.place_power、sch.place_netlabel（加 READ_ACTIONS 和 doc.open/doc.save，lcedaapply.py:89-113）；经 _argv 走官方 CLI invoke（不是 bridge daemon）。执行序：parts→逐件 component_pins 对 dx/dy（不符停在线前）→wires→flags→可选 labels→可选 save（save 默认 False）。baseline：空 baseline 在 _verify_baseline :2095-2096 直接 return（不做页 census 比对，也不是「拒绝非空页」，而是「不声明不检查」）；非空 baseline 在 :2113-2141 用 _project_official_sections 投影官方 geometry 后调 drawapply.guard_problems 比对（docs/draw-agent-assets.md:187 与 draw-development-process.md:94 写的「只接受空 baseline」与当前代码不完全同步）。超时/断连 outcome='unknown'、retry='not-attempted' 禁盲重试。
- **对「陌生题单个子代理从零画整图」的卡点**：普通子代理在 CLI 层摸不到它（没有 boardwise lceda apply 或 edit apply --lceda verb）；即便在 Python 里直接调，也吃的是编译器 draw-module 计划而非任意手摆新增请求，且缺属性值/可见性落地。（分类：c（真缺公开受守卫 CLI 入口与通用新增/属性 op 覆盖））

#### `d3_official_lceda_cli_and_invoke_division` 官方 LCEDA CLI（boardwise lceda 或外部官方 CLI）能否放原理图图元、与 bridge 分工

- **能否用现有工具做**：boardwise-lceda-readonly-no / official-raw-invoke-capable-but-unwrapped
- **精确入口（CLI / Python API + 文件:行号）**：boardwise 封装 CLI：`boardwise lceda status|preflight|drc|netlist|render`（--help 实测 exit 0，5 个全只读；--help 原文：Read-only adapter ... No subcommand starts a GUI fallback）。源码 src/boardwise/lceda_cli.py:1-14, :519-535（_argv 固定 invoke），probe_cli_command 仅允许 doctor/session-list/help（:1708-1741）。外部官方 CLI 原生能力：`lceda-pro.exe invoke --session <id> --code <JS> --timeout <ms>` 可在编辑器 session 内执行任意扩展 API JS（含 sch_PrimitiveComponent.create / createNetFlag / Wire.create 等在线 API），官方 `doc api` 族可离线查 API 签名。
- **必填输入合同**：`官方 invoke 必须给已存在的官方 CLI session id（由 lceda-pro open 创建）`；`boardwise lceda 各只读子命令须显式 --cli（或安装发现）与 --session，并核 expected project/page uuid`
- **证据等级与实测结果**：等级 = **仅代码存在**；本次结果说明 = boardwise lceda --help verified (exit 0, 5 read-only subcommands); official invoke placement NOT executed this batch。证据文件（相对本目录，均可直接打开复核）：`probe_evidence/07_bridge_and_official_actions.json`、`probe_evidence/01_cli_help_contracts.json`
- **已知拒绝或边界**：三方通道分工（实测与源码证据）：① boardwise bridge = 自建 daemon(61190)+connector 扩展，写动作白名单/风险档/工程写白名单/R1–R3 明确，承载 draw apply、edit apply、moveblock、bridge call；② 官方 CLI 经 boardwise `lceda_cli.py` = 封闭只读证据适配器（status/preflight/DRC/Protel2 netlist/render），刻意不暴露任意 JS invoke（lceda_cli.py:4-7），岳 2026-12-07 裁为主只读通道、bridge 兼容回退（docs/handoff.md:36, docs/draw-agent-assets.md:288）；③ 官方原生 invoke / LcedaApplier = 在宿主内置 bridge service 的 session 里跑 JS，LcedaApplier 把它收窄成 draw-module 模板，而直接手调官方 invoke 写图元等于绕开 boardwise ChangePlan/moveblock 守卫。
- **对「陌生题单个子代理从零画整图」的卡点**：子代理如果以为 `boardwise lceda` 能放件会直接找不到命令；如果绕过去直接调官方 `lceda-pro invoke --code ...` 放件，虽然技术上官方支持，却脱离了 boardwise 受守卫闸与逐脚后置合同（且本阶段禁真机/GUI/联网）。（分类：a（boardwise 命名容易让人把官方原生 invoke 能力与 boardwise lceda 只读封装混淆；分工在源码清晰但手册入口易误读））

### 4. 局部精修与看图（机器闸）

| ID | 能力项 | 能否用现有工具做 | 证据等级 | 卡点分类 |
| --- | --- | --- | --- | --- |
| `d4_move_propose_moveblock` | draw move-propose → edit plan --move → moveblock → edit apply（agent-adjusted 主链） | yes-on-existing-base-only（仅既有底稿局部修改；白纸不能起图） | 仅代码存在 | b（前置：必须已有底稿/初稿）+ c（部分局部形状无受守卫表达，但已有窄集） |
| `d4_attribute_moves` | PlanAttributeMove 与 sch.move_attribute 文字/属性微调 | partial（只移已有 ATTR 的位置/旋转/对齐/值可见性，不能新建文字或改属性值） | 仅代码存在 | b（前置：目标 ATTR 已存在）+ c（无通用新建电气标签的 edit op） |
| `d4_sync_flags_vs_replace` | sync-flags（eprj3gen sync_flag_name_attr）到底是离线属性同步还是换旗 | sync-only（纯离线同步旗 Name ATTR 坐标/对齐；不是换旗，也不改网名） | 离线探针本次实测通过 | a（返回 summary.checked/skipped 语义比单看 exit 0 重要）+ b（旗记录须带全库/分类标记才能被识别） |
| `d4_grid_tools` | draw eprj3 grid-audit 与 snap-grid（5 网格审计与吸附） | yes-offline（对既有 .esch2 页做 5 网格检查与坐标吸附） | 离线探针本次实测通过 | none（本步骤内工具可用） |
| `d4_audit_page` | draw eprj3 audit-page（Gate 1 离线自审）与已知口径缺口（丙校准 REPORT:133-139） | partial（自审器存在且实测多项硬检查有效，但有已复现的内部 T 漏并、y 符号混比与可见字口径缺口） | 离线探针本次实测通过 | c/⑦ 交叉（audit-page 内部 T 与 y 坐标比较属实现故障⑦/自检尺缺陷候选，丙校准已走 §0.3 前两步待岳裁；本批零 src 改动）+ b（必须显式给 --expected-nets） |
| `d4_draw_lint` | draw lint（离线回放 vs 活页输入要求与 skipped 语义） | yes-with-required-sidecars（离线可用 --snapshot 回放；完整判断需 --render/--bodies/--netlist 齐全并核 skipped 为空） | 离线探针本次实测通过 | a（skipped/exit 0 语义）+ b（需要完整 sidecar：SVG render、实测 body 盒、宿主网表） |
| `d4_islandedit_semantic` | 语义拆/接岛 isolate_part / attach_part | data-api-only（只改 PresentationSpec 分岛结构数据，不写画布、不产 ChangePlan） | 仅代码存在 | c（真缺画布级通用 isolate/attach 执行命令） |

#### `d4_move_propose_moveblock` draw move-propose → edit plan --move → moveblock → edit apply（agent-adjusted 主链）

- **能否用现有工具做**：yes-on-existing-base-only（仅既有底稿局部修改；白纸不能起图）
- **精确入口（CLI / Python API + 文件:行号）**：CLI：`boardwise draw move-propose`（--evidence 产 v1 或 --layout 产 v2 工作单）→ `boardwise edit plan --move --work-order <wo.json> ...`（live 或 `--layout` 离线）→ `boardwise edit preview` / `boardwise edit apply <plan.json>`。实现：engines/agentadjusted.py、engines/moveblock.py、core/changeplan.py PlanMove/PlanWireOp/PlanAttachmentOp。
- **必填输入合同**：`v1 需既有 V4 页证据或 designators/grid delta 与语义理由；v2 --layout 需已编译 boardwise-layout-plan 且带齐 --circuit/--presentation/--profiles/--page-box（--help 实测）`；`live edit plan/apply 需 bridge 在线与写授权`；`离线 --layout 计划须过 after-proof（.after.json）`
- **证据等级与实测结果**：等级 = **仅代码存在**；本次结果说明 = help-and-gate-probe-verified: draw move-propose --help exit 0；坏 work-order 在 bridge 前 exit 5 实测；edit apply 离线计划拒于 _open_cli 前（代码证据）。证据文件（相对本目录，均可直接打开复核）：`probe_evidence/01_cli_help_contracts.json`、`probe_evidence/06_edit_changeplan_lcedaapply.json`
- **已知拒绝或边界**：白纸边界原文 docs/draw-development-process.md:81：move 不能无底稿起图，moveblock 在已有图元上移动与重连线。已支持边界（draw-development-process.md:93, assets:149-158）：v1 整块平移；keep/move-with-group（限一脚一直 stub 一末端附件）/远端标签 move-to（5 网格）；700T netflag delete+place_power 同形替换、V4 wire-attr 换 id、wireRoutes:straight；v2 单个未镜像普通件 0/90/180/270 旋转+平移；显式 wirePaths、700AF 窄锚共享干线、700AL v1 多器件同 delta 既有 T 唯一迁移。具名拒：镜像件/多器件同时旋转/CBB/netflag 旋转、无 wire 直接脚附件、弯 stub 随动、无法由 after wireOps 唯一重证的既有 junction、跨未受影响线 T。离线 --layout 计划被 edit apply 三重锚拒（cli.py:40225-40242，在 _open_cli :40303 之前），离线计划可读不可执行。
- **对「陌生题单个子代理从零画整图」的卡点**：初稿没画出来之前，这条主链完全帮不上忙；初稿有了之后，复杂拆接/跨线 T/镜像旋转等常见修图诉求仍会被具名拒绝。（分类：b（前置：必须已有底稿/初稿）+ c（部分局部形状无受守卫表达，但已有窄集））

#### `d4_attribute_moves` PlanAttributeMove 与 sch.move_attribute 文字/属性微调

- **能否用现有工具做**：partial（只移已有 ATTR 的位置/旋转/对齐/值可见性，不能新建文字或改属性值）
- **精确入口（CLI / Python API + 文件:行号）**：src/boardwise/core/changeplan.py PlanAttributeMove（:631）+ bridge 动作 sch.move_attribute（docs/bridge.md:455）；器件属性值写入走另一动作 sch.set_component_attribute（docs/bridge.md:484）。
- **必填输入合同**：`owner_kind（part/wire 等）、spec_id 或 wire_index、role（如 reference/value/net）定位`；`x/y/rotation/align_mode 至少给需改项；version 2 才支持 value_visible（布尔）`；`live 必须唯一解析父图元与实际 ATTR 行并核对 expectedKey/expectedValue`
- **证据等级与实测结果**：等级 = **仅代码存在**；本次结果说明 = code-and-doc-verified (no live call)。证据文件（相对本目录，均可直接打开复核）：`probe_evidence/06_edit_changeplan_lcedaapply.json`、`probe_evidence/07_bridge_and_official_actions.json`
- **已知拒绝或边界**：封闭写面拒 key/value/keyVisible/font/colour（docs/bridge.md:455）；不能清空网名；valueVisible=false 前必须能回读 getState_ValueVisible；LcedaApplier 不执行 attribute_moves（lcedaapply.py:2035-2041）。
- **对「陌生题单个子代理从零画整图」的卡点**：它只能挪字和藏重复网名，不能靠它给漏画的信号补一个有电气作用的标签。（分类：b（前置：目标 ATTR 已存在）+ c（无通用新建电气标签的 edit op））

#### `d4_sync_flags_vs_replace` sync-flags（eprj3gen sync_flag_name_attr）到底是离线属性同步还是换旗

- **能否用现有工具做**：sync-only（纯离线同步旗 Name ATTR 坐标/对齐；不是换旗，也不改网名）
- **精确入口（CLI / Python API + 文件:行号）**：CLI：boardwise draw eprj3 sync-flags <page.esch2> --out <new.esch2> [--json out.json]（draw eprj3 --help 实测）；Python：sync_flag_name_attr（src/boardwise/engines/eprj3gen.py:354）。换旗能力另见 moveblock 700T netflag delete+place_power 与 bridge sch.delete_primitives + sch.place_power。
- **必填输入合同**：`必填输入 .esch2 页文本/记录，--out 必填且不得解析到输入文件自身（也不允许与 --json 冲突）`；`旗需被解析器 _net_markers 正确识别为旗标；rotation=0 且非镜像等支持形态才更新（非零旋转/未知类跳过并列 reason）`
- **证据等级与实测结果**：等级 = **离线探针本次实测通过**；本次结果说明 = pass: 合法 GND 旗 checked=1 updated=1，Name ATTR (null,null,null)->(240.0,275.0,CENTER_MIDDLE)，exit 0；--out==input exit 2 且输入字节不变；未识别旗对照组 checked=0/updated=0 且 exit 0。证据文件（相对本目录，均可直接打开复核）：`probe_evidence/02_eprj3_sync_and_grid.json`
- **已知拒绝或边界**：GND Name 目标 (fx,fy-25) align=CENTER_MIDDLE；Power Name (fx,fy+15) align=CENTER_BOTTOM（draw.md:78-80）。重大实测坑：手写旗若未被识别为旗（本批第一组手写最小旗触发），sync-flags 报 exit 0 但 checked=0/updated=0，Name 仍 null；必须同时看 JSON summary.checked/updated 而不能只看退出码。
- **对「陌生题单个子代理从零画整图」的卡点**：子代理把 exit 0 当「旗名已修好」会漏掉未识别旗或 skipped 旗；而真正把 5V 旗换成 GND 旗、换网名靠 sync-flags 做不到。（分类：a（返回 summary.checked/skipped 语义比单看 exit 0 重要）+ b（旗记录须带全库/分类标记才能被识别））

#### `d4_grid_tools` draw eprj3 grid-audit 与 snap-grid（5 网格审计与吸附）

- **能否用现有工具做**：yes-offline（对既有 .esch2 页做 5 网格检查与坐标吸附）
- **精确入口（CLI / Python API + 文件:行号）**：boardwise draw eprj3 grid-audit <page> [--json out] / snap-grid <page> --out <new.esch2> [--json out]（eprj3gen.py:571, :599）。
- **必填输入合同**：`既有 .esch2 输入；snap-grid 必填 --out 新文件（拒原地覆盖）`；`--json 放子命令后`
- **证据等级与实测结果**：等级 = **离线探针本次实测通过**；本次结果说明 = pass: grid-audit 检出 off-grid-5（checked=8, offGrid=2）exit 1；snap-grid exit 0 changedFields=2 changedRecords=1；输入文件 SHA 未变。证据文件（相对本目录，均可直接打开复核）：`probe_evidence/02_eprj3_sync_and_grid.json`
- **已知拒绝或边界**：snap_to_grid5 只把坐标吸到 5 的倍数，不改 parentId/电气归属；snap-grid --json 不含 text（完整文本在新 --out 文件里）。
- **对「陌生题单个子代理从零画整图」的卡点**：只治网格对齐，不判断该不该连这根线、标签是否贴桩（标签贴桩需 plan_label_placement 建议再由调用方写回）。（分类：none（本步骤内工具可用））

#### `d4_audit_page` draw eprj3 audit-page（Gate 1 离线自审）与已知口径缺口（丙校准 REPORT:133-139）

- **能否用现有工具做**：partial（自审器存在且实测多项硬检查有效，但有已复现的内部 T 漏并、y 符号混比与可见字口径缺口）
- **精确入口（CLI / Python API + 文件:行号）**：CLI：boardwise draw eprj3 audit-page <page.esch2> [--expected-nets nets.json] [--expected-nc nc.json] [--sheet-attrs attrs.json] [--json out.json]（src/boardwise/engines/eprj3gen.py:1813）。
- **必填输入合同**：`--expected-nets：期望网表映射 {netName: [Designator.PinNumber,...]}（不传则 expectedNetlistChecked=false）`；`--expected-nc：期望 NC 脚列表`；`--sheet-attrs：可选图幅 ATTR 覆盖/补充`
- **证据等级与实测结果**：等级 = **离线探针本次实测通过**；本次结果说明 = defect-reproduced-and-guards-verified: 不传 expected-nets 时 expectedNetlistChecked=false；null Name 报 flag-name-attr-null；标题栏禁地 title-block-intrusion 实测拦下；内部 T 最小 2 段正反对照实测复现漏并；负 y 实测报 outside-sheet。证据文件（相对本目录，均可直接打开复核）：`probe_evidence/03_eprj3_audit_and_t_junction.json`
- **已知拒绝或边界**：丙校准 REPORT:133-139（docs/verification/ref-calib-1226/REPORT.md）三类口径问题本次在当前 HEAD 复核：① 内部 T 漏并（丙指 eprj3gen.py .esch2 并查层漏，LayoutPlan 层 readability._derive 有 _segment_links）：本批同 lineGroup 内部 T 例把 T1.1/T2.1 拆成 NET1/NET2 并报 VCC_3V3 net-member-mismatch missing ['T1.1','T2.1']，共享端点对照组合并成同一 NET1；② 负 y 混比（outside-sheet 代码行 eprj3gen.py:1938）：负 record y 直接和 (0,0,1200,700) 比，本批实测报 placement anchor (135,-555) lies outside sheet (0.0,0.0,1200.0,700.0)；③ 文字口径（eprj3gen.py:1079 只认 key in ('Designator','Value') 漏参考 'Name' 值字，及隐藏 valueVisible=False 旗名处理）。另注意：对照组若只凭铜连通派生自动名 NET1 而期望网名叫 VCC_3V3，也会报 net-member-mismatch——期望表按网名核对时需让标签/旗命名与期望网一致或按成员集合口径核对。
- **对「陌生题单个子代理从零画整图」的卡点**：陌生题若用内部 T 接布线，audit-page 会把本来连通的网误报断网（假红），诱导子代理反复改线或改期望表；反之未传 --expected-nets 时 ok=True 也不代表网表对。（分类：c/⑦ 交叉（audit-page 内部 T 与 y 坐标比较属实现故障⑦/自检尺缺陷候选，丙校准已走 §0.3 前两步待岳裁；本批零 src 改动）+ b（必须显式给 --expected-nets））

#### `d4_draw_lint` draw lint（离线回放 vs 活页输入要求与 skipped 语义）

- **能否用现有工具做**：yes-with-required-sidecars（离线可用 --snapshot 回放；完整判断需 --render/--bodies/--netlist 齐全并核 skipped 为空）
- **精确入口（CLI / Python API + 文件:行号）**：CLI：`boardwise draw lint [--snapshot sch_geometry.json] [--render page.svg] [--bodies bodies.json] [--netlist netlist.json] [--json out.json]`（离线回放）；活页默认 `--page <uuid>`（或 --project/--instance）。
- **必填输入合同**：`--snapshot：捕获的 sch.geometry JSON`；`--render：同页捕获的宿主 SVG render（文字盒来源，缺它文字谓词 unreadable）`；`--bodies：sch.geometry bboxIds 实测 body 盒（缺它 L3/L4 body 半部 unreadable）`；`--netlist：宿主 sch.netlist JSON（供 3 条 L12 电学谓词）`；`活页路径会做 doc.open 聚焦再切回（动 tab 焦点但内容只读）`
- **证据等级与实测结果**：等级 = **离线探针本次实测通过**；本次结果说明 = offline-replay-pass-with-skips: --snapshot tests/fixtures/ch340_p1_geometry.json 不带 --netlist/--render/--bodies 实测 exit 0，skipped=[L12-two-pin-same-net, L12-ground-supply-pin-short, L12-ground-flag-absent-from-netlist, L11-part-overlap]；空 geometry 快照实测 exit 2。证据文件（相对本目录，均可直接打开复核）：`probe_evidence/09_draw_lint_replay.json`、`probe_evidence/01_cli_help_contracts.json`
- **已知拒绝或边界**：本批 lint_real0 实测关键字段：exitCode=0，predicates={L6-wire-crossing:1, L8-flag-orientation:6}，skipped 四条如上——实锤「exit 0 不等于电学一致/全谓词跑过」。docs/draw-development-process.md:218 要求核对 skipped 为空才准写 0E/0W/0I。
- **对「陌生题单个子代理从零画整图」的卡点**：子代理跑一个最小 snapshot 看到 exit 0 就报 lint 过，实际上一半谓词 skip 了。（分类：a（skipped/exit 0 语义）+ b（需要完整 sidecar：SVG render、实测 body 盒、宿主网表））

#### `d4_islandedit_semantic` 语义拆/接岛 isolate_part / attach_part

- **能否用现有工具做**：data-api-only（只改 PresentationSpec 分岛结构数据，不写画布、不产 ChangePlan）
- **精确入口（CLI / Python API + 文件:行号）**：Python API：src/boardwise/engines/islandedit.py 的 isolate_part / attach_part（docs/draw-agent-assets.md:148）。无 CLI。
- **必填输入合同**：`目标 part 与源/目标 island 结构；传 circuit= 才跑完整网表关系校验（不传只校验结构半段）`
- **证据等级与实测结果**：等级 = **仅代码存在**；本次结果说明 = code-and-assets-table-verified (no canvas write capability)。证据文件（相对本目录，均可直接打开复核）：`probe_evidence/06_edit_changeplan_lcedaapply.json`
- **已知拒绝或边界**：必须处理 core/owner 依赖、重复件、跨 group 与 seriesBranches 拒绝；清理过期 attachment 但不自动搬画布器件/线（docs/draw-agent-assets.md:148,272）。
- **对「陌生题单个子代理从零画整图」的卡点**：改 spec 里的分岛归属不会自动把活页上已画好的器件连过去；画布级通用拆/接没有受守卫命令。（分类：c（真缺画布级通用 isolate/attach 执行命令））

### 5. 回读与原生视觉验收

| ID | 能力项 | 能否用现有工具做 | 证据等级 | 卡点分类 |
| --- | --- | --- | --- | --- |
| `d5_protel2_and_sch_netlist` | 宿主 Protel2 导出与 sch.netlist（Gate 2 逐脚对拍输入） | online-yes（两条在线通道存在；必须保存并重载后取，本批未连真机） | 历史真机已验（注明证据路径） | b（前提：真机写入+保存+关闭重载闭环） |
| `d5_pins_geometry_readback` | 组件 pins / geometry / readback / list_attributes 回读 | online-yes（只读回读动作齐全；本批未连 bridge） | 仅代码存在 | b（在线实测前提） |
| `d5_export_render_vs_getExportDocumentFile` | 原生视觉：export.render 与 getExportDocumentFile（Gate 3） | online-yes（文档渲染通道存在；export.render 在原理图底层就是调 getExportDocumentFile；离线预览不能替代） | 历史真机已验（注明证据路径） | b（真机在线渲染与独立视觉上下文） |
| `d5_lceda_drc_preflight_status` | boardwise lceda status/preflight/drc 与 bridge sch.drc_check | online-readonly-yes（只读原生证据；历史真机已验，本批未重跑） | 历史真机已验（注明证据路径） | b（在线 session 与身份前提） |
| `d5_offline_preview_renderers` | 离线预览器 render_schematic_svg / render_symbol_svg / svgpreview LayoutPlan SVG | offline-diagnostic-only（离线诊断预览可跑通特定输入，但本次合成页实测被严格输入合同拒绝；均非原生视觉证据） | 离线探针本次实测通过 | b（需要完整规范的原生 .esch2 输入） |

#### `d5_protel2_and_sch_netlist` 宿主 Protel2 导出与 sch.netlist（Gate 2 逐脚对拍输入）

- **能否用现有工具做**：online-yes（两条在线通道存在；必须保存并重载后取，本批未连真机）
- **精确入口（CLI / Python API + 文件:行号）**：通道 A（bridge）：`sch.netlist`（参数 type，docs/bridge.md:452；编辑器网表导出 getNetlistFile）与 `sch.doc.save`（docs/bridge.md:485）。通道 B（官方 CLI 只读主通道）：`boardwise lceda netlist`（--help 实测：Read the focused schematic's native netlist text (fixed Protel2)；src/boardwise/lceda_cli.py 经 getNetlistFile 固定 Protel2）。手册 Protel2 直调写法：`eda.sch_ManufactureData.getNetlistFile("badge_netlist", "Protel2")`（docs/draw.md:76；大字符串切片读防截断）。
- **必填输入合同**：`在线宿主 + 对应通道（bridge 需 daemon+connector；lceda netlist 需官方 CLI session + --project/--page 身份预检）`；`导出前须先 sch.doc.save——bridge --help 实测原文：required before the netlist export, which returns nothing for a never-saved project`；`持久化闭环：真实写入→宿主保存→关闭并从磁盘重新加载→重载后 Protel2（docs/draw-development-process.md:226-229）`；`工程级网表要按本页 Unique ID/组件映射过滤其它页同名网；位号可能被宿主重编号，用坐标+rotation+mirror+UniqueId 交叉映射（draw-development-process.md:222-223）`
- **证据等级与实测结果**：等级 = **历史真机已验（注明证据路径）**；本次结果说明 = not-rerun-this-batch; historical-live-pass recorded (boardwise_lceda_netlist 38,563 B / 2,792 lines Protel2)。证据文件（相对本目录，均可直接打开复核）：`probe_evidence/01_cli_help_contracts.json`、`docs/handoff.md:39`（本地忽略路径的关键字段已同步摘入本文与 `probe_evidence/09_draw_lint_replay.json`）、`docs/draw-agent-assets.md:214,288-290`（本地忽略路径的关键字段已同步摘入本文与 `probe_evidence/09_draw_lint_replay.json`）
- **已知拒绝或边界**：判据（draw-development-process.md:222）：期望网成员集合 100% 精确相等、显式 NC 不在多脚网、未提及脚按 01 合同、0 脚跨多网、0 意外多脚自动名网、业务位号集合相等；每轮至少 1–2 项错网变异负控（:224）。历史证据路径：`evidence/lceda-cli-netlist/PCB1-ACCEPTANCE.md` 与 `docs/draw-agent-assets.md:290`（本批只读文档核对，本地 evidence 文件存在性未作 Gate 2 重验）。
- **对「陌生题单个子代理从零画整图」的卡点**：离线阶段没有任何工具能提前产出宿主 Protel2；未保存的工程 netlist 可能返回空，未重载内存的网表不能证明落盘。（分类：b（前提：真机写入+保存+关闭重载闭环））

#### `d5_pins_geometry_readback` 组件 pins / geometry / readback / list_attributes 回读

- **能否用现有工具做**：online-yes（只读回读动作齐全；本批未连 bridge）
- **精确入口（CLI / Python API + 文件:行号）**：bridge 动作：`sch.component_pins`（primitiveId → x/y/number/name/rotation/length，docs/bridge.md:471）、`sch.geometry`（bboxIds 可选，docs/bridge.md:453）、`sch.readback`（includePrimitives/refs/uuid 等，docs/bridge.md:447）、`sch.list_attributes`（pageUuid, parentPrimitiveId，docs/bridge.md:454）、`doc.list`（docs/bridge.md:486）、`sys.identity`（docs/bridge.md:432）。
- **必填输入合同**：`bridge 在线`；`R1 先 doc.list/sys.identity 核工程名、projectUuid、pageUuid`；`读pins 用 sch.component_pins（不是 sch_PrimitivePin.getAll()——draw.md:125 记载页级 sch_PrimitivePin.getAll() 为空）`
- **证据等级与实测结果**：等级 = **仅代码存在**；本次结果说明 = catalog-and-source-verified (zero bridge calls this batch)。证据文件（相对本目录，均可直接打开复核）：`probe_evidence/07_bridge_and_official_actions.json`
- **已知拒绝或边界**：sch.readback 的 unreadable/problems 非空不能当可靠输入；sch.geometry 的 netflag `Component.name` 是字形名（如 Power-5V/Ground-PGND）不是网名，网名读 `Global Net Name`/`Net`/`Name`（坑 51，docs/draw-development-process.md:339）。
- **对「陌生题单个子代理从零画整图」的卡点**：契约先实测（AGENTS.md:35）靠这些动作在真机采样；纯离线 Agent 无法凭空知道立创某符号实际脚尖坐标。（分类：b（在线实测前提））

#### `d5_export_render_vs_getExportDocumentFile` 原生视觉：export.render 与 getExportDocumentFile（Gate 3）

- **能否用现有工具做**：online-yes（文档渲染通道存在；export.render 在原理图底层就是调 getExportDocumentFile；离线预览不能替代）
- **精确入口（CLI / Python API + 文件:行号）**：bridge 动作 `export.render`（params: format, scope, ids, fileName, pageUuid, timeoutMs，docs/bridge.md:450；本次 bw_bridge --help 实测原文：On a schematic page this is the *document* render via sch_ManufactureData.getExportDocumentFile — the acceptance image）。宿主 API 直调：`eda.sch_ManufactureData.getExportDocumentFile(...)`（docs/draw.md:77）。官方 CLI：`boardwise lceda render`（--help 实测：Render the focused schematic to one local native PNG artifact，多页 zip 选图见 docs/draw-agent-assets.md:219）。
- **必填输入合同**：`传目标 pageUuid（不能只靠当前焦点）`；`多页工程先激活目标页并轮询 getCurrentDocumentInfo().uuid 一致、再等约 1.2s 再导出（否则 getExportDocumentFile 会挂，坑 23，docs/draw.md:77）`；`多页返回 zip 时按页解出核对（draw-development-process.md:233）`；`独立视觉：全新上下文 critic 先盲读 + 主代理亲看 PNG（:234-236），对照 S-01…S-22 与 P7 拒收清单`
- **证据等级与实测结果**：等级 = **历史真机已验（注明证据路径）**；本次结果说明 = not-rerun-this-batch; historical-live-pass recorded (lceda render PNG 281,796 B 1191x846; badge native PNG)。证据文件（相对本目录，均可直接打开复核）：`probe_evidence/01_cli_help_contracts.json`、`docs/draw-agent-assets.md:203,290`（本地忽略路径的关键字段已同步摘入本文与 `probe_evidence/09_draw_lint_replay.json`）
- **已知拒绝或边界**：export.screenshot / getCurrentRenderedAreaImage 视口截图返回缓存帧，不作验收证据（draw-development-process.md:233）。宿主 format validate 0 warning ≠ 宿主 ERC 0 hint（docs/draw.md:77 需另跑 sch_Drc.check(true,false,true)）。历史证据路径：`evidence/lceda-cli-render/PCB1-ACCEPTANCE.md`、`docs/verification/d1-eprj3-gen/REPORT.md` 及徽章验收记录（本次未重跑）。
- **对「陌生题单个子代理从零画整图」的卡点**：Gate 3 完全依赖在线宿主原生渲染；任何离线 SVG（svgpreview/render_schematic_svg/draw compile preview）都只是诊断候选，不能充当三关第三关。（分类：b（真机在线渲染与独立视觉上下文））

#### `d5_lceda_drc_preflight_status` boardwise lceda status/preflight/drc 与 bridge sch.drc_check

- **能否用现有工具做**：online-readonly-yes（只读原生证据；历史真机已验，本批未重跑）
- **精确入口（CLI / Python API + 文件:行号）**：CLI：`boardwise lceda status | preflight | drc`（--help exit 0；子命令有 status/preflight/drc/netlist/render）；bridge 动作 `sch.drc_check`（strict, userInterface, includeVerboseError，docs/bridge.md:439）。
- **必填输入合同**：`lceda 子命令需显式 --cli 与 --session 并核 --project/--page（--page-type schematic）`；`在 Medium 完整性正常标签宿主/安装路径运行（E:\boardwise 树内 Low 标签副本历史失败，见 MEDIUM-ACCEPTANCE.md）`
- **证据等级与实测结果**：等级 = **历史真机已验（注明证据路径）**；本次结果说明 = not-rerun-this-batch; historical-live-pass recorded。证据文件（相对本目录，均可直接打开复核）：`probe_evidence/01_cli_help_contracts.json`、`docs/handoff.md:36-38`（本地忽略路径的关键字段已同步摘入本文与 `probe_evidence/09_draw_lint_replay.json`）
- **已知拒绝或边界**：历史真机证据路径：`evidence/lceda-cli-transport/MEDIUM-ACCEPTANCE.md`（status connected=true、preflight 负控 TARGET_MISMATCH 与正向 exit 0、PCB 后 schematic DRC 读回 26 warn state=failed）与 `evidence/lceda-cli-dsh/REAL-CALL.md`（另一页 preflight complete、0 项）。两页读数不混写；退出 0 只表示证据完整读取，不表示 clean（docs/handoff.md:37,39）。
- **对「陌生题单个子代理从零画整图」的卡点**：给 Agent 的是证据不是 verdict；不能把 lceda drc 退出 0 写成「DRC 通过」。（分类：b（在线 session 与身份前提））

#### `d5_offline_preview_renderers` 离线预览器 render_schematic_svg / render_symbol_svg / svgpreview LayoutPlan SVG

- **能否用现有工具做**：offline-diagnostic-only（离线诊断预览可跑通特定输入，但本次合成页实测被严格输入合同拒绝；均非原生视觉证据）
- **精确入口（CLI / Python API + 文件:行号）**：Python API：boardwise.engines.svgpreview.render_schematic_svg(path)（src/boardwise/engines/svgpreview.py:505）与 render_symbol_svg(symbol, rotation=0, mirror=False)（:395）；CLI draw compile --out 也会写候选预览 SVG。
- **必填输入合同**：`render_schematic_svg 要求 standalone .esch2（load_epru_text meta.standalone）、已声明 Width/Height（_source_sheet_size）、可解析 source placement 与 sheet frame（:513-525），导线 run 完整未 unresolved（:538-539）`
- **证据等级与实测结果**：等级 = **离线探针本次实测通过**；本次结果说明 = probe-ran-receipts-recorded: 本批对 2 个实际存在样本执行 render_schematic_svg——合成手写页报 ValueError: unresolved source placement or ambiguous sheet frame；tests/fixtures/eprj3_synth/sch/Schematic1/P1.esch2 报 ValueError: source sheet requires declared Width and Height（第 3 步想找含 Width 的 .esch2 样本未匹配到，故只实跑这 2 个样本）。证据文件（相对本目录，均可直接打开复核）：`probe_evidence/04_eprj3_apis_and_preview.json`
- **已知拒绝或边界**：docstring 原文（svgpreview.py:506-511）：Replay one standalone .esch2 page in its declared frame for offline inspection... Excludes title tables and editor paint styles. Never routes or verifies the circuit and never calls the host. 不含标题栏表格与精确宿主样式（docs/draw-agent-assets.md:208）。
- **对「陌生题单个子代理从零画整图」的卡点**：即使离线预览画出来，也不含标题栏表格和原生线宽字形，不能替代 Gate 3 原生 PNG；手写合成 .esch2 若缺原生 placement/sheet 细节还会直接 ValueError。（分类：b（需要完整规范的原生 .esch2 输入））

## 5. 「工具做不到」的 a/b/c 归类、最小复现设想与文档-代码偏差纠正

按任务书第④节，每条「做不到」必须落到三类之一（c 写最小复现设想但不改 `src/`）；另把属于**实现故障（总纲工具侧⑦）**的问题单列，避免把「自检尺算错」误判成「缺画法工具」而提错引擎需求。

### 5.1 a 类 — 现成工具有，只是用法/手册/回执反馈没写清（改 SOP、作业指引与读回执规则可解，不改引擎）
- 官方 format validate 在手册（docs/draw.md:73）只写 `--file`，未写 `--json`、未写 DSH 子进程须剥离 ELECTRON_RUN_AS_NODE=1、未写 Python Popen 管道只回 CRLF 需按丙校准 ledger.md:9 用 Start-Process 文件重定向（实测超时/CRLF/exit1，probe_evidence/08）。
- SOP 写「官方 lceda-pro CLI 新建独立 .eprj3」（docs/draw.md:67），但官方 4.1.123 CLI 根本没有 project create 子命令，`open` 对不存在路径抛 `database not exists`；真实建容器 API 是编辑器内 `dmt_Project.createProject`（手册没写这条调用链与模式限制）——属于用法/文档与反馈误导（a），叠加下述 b 条件。
- `draw eprj3 sync-flags` / `audit-page` 对未被识别为旗的组件 exit 0 且 checked=0（probe_evidence/02），以及 `draw lint` 不传 --netlist 时 exit 0 但 skipped 4 项（本次实测）——属 Agent 读回执/反馈口径问题（a），须教子代理核 summary.checked 与 skipped，而不是加引擎算法。
- `draw compile` 的 `--out`/`--json` 父目录需调用方预建（本批 exit 5 实测），属 CLI 使用细节（a）。
- 官方原生 `lceda-pro invoke` 有任意 JS 能力，但 boardwise `lceda` 刻意只读封闭、`LcedaApplier` 内部模板受限——子代理易凭名字猜错（a），须按通道分工表选择。

### 5.2 b 类 — 工具链存在，但需上游规格 / Profile / 库数据 / 活页前提才能用（靠 01 意图冻结与输入准备工序解）
- draw compile 三件套：CircuitSpec（脚网/NC/极性/LCSC 电气事实）+ PresentationSpec（功能分岛/core/mainPaths/attachments 规则）+ 真机实测 SymbolProfile（v4-facts --out-profiles 不重测文字几何，离线仓库 profile 只作未校准替身）（draw compile 与 v4-facts --help、SKILL.md:355）。
- ensure_flag_library_blocks 需要调用方自带真实库 SYMBOL/DEVICE 文档块；旗 Name 同步/库引用还要求旗 COMPONENT/ATTR 库标记完整能被 _net_markers 识别（b + 合同用法）。
- audit-page 必须传 --expected-nets（及必要的 --sheet-attrs/--expected-nc）才算核过网表；draw lint 必须配齐 --netlist/--render/--bodies 并核 skipped 为空；sync-flags 只治旗名坐标不治缺库块。
- Gate 2 Protel2 与 Gate 3 原生 PNG 必须真机在线、先 save 再关闭从磁盘重载（doc.open 只切标签不重载），pageUuid 核对、标题栏禁地、等 1.2s 防导出挂死——这是真机闭环前提（b），离线三件套/离线预览无法替代。
- 官方 dmt_Project.createProject 的 fileFormat=EPRJ3 只在半离线/全离线模式生效，且工程树异步要 waitForReady——运行模式与会话准备前提（b）。

### 5.3 c 类 — 现有受守卫接口确实没有该操作（真缺操作候选；只登记 + 最小复现设想，本批不改 `src/`）
- **`c-1` 离线受守卫空白 .eprj3 容器/页骨架初始化入口（或 boardwise 封装的工程骨架初始化器）**
  - 最小复现设想：在空目录尝试用现有公开 boardwise CLI/模块 API 创建一个含 1 页 A4 SCH_PAGE 的 .eprj3 文件夹工程：boardwise 顶层 29 个命令无 project create；draw eprj3 四子命令都要求已有 .esch2；eprj3gen 8 函数无容器输出；官方 CLI `lceda-pro open --path <不存在目录>` 在官方源码中直接 throw `database not exists`。无需改 src 即可复现「无任何受守卫命令返回新建容器路径」。
  - 边界与处置纪律：登记缺口候选；若未来要补须按 AGENTS.md §0.3 三步单独报批，本阶段严禁自搓平行序列化格式。
- **`c-2` 离线受守卫的器件实例/WIRE-LINE/电气 NET ATTR/标签写回生成器（把 Agent 的 part+pose+wire-polyline+label 意图转成合规 .esch2 记录并写回）**
  - 最小复现设想：给 eprj3gen 传 parts=[{designator:'R1',symbolRef:'sym-r',x:100,y:200,rotation:0}]、wires=[[[100,200],[150,200]]] 查找可消费此模型的公开函数：render_esch2_text 只读 payload['text']（实测 TypeError），sync/snap/grid/audit 都只改或读已有行，plan_label_placement 只返回独立 placements JSON 不写回 page。最小期望缺口回执：无公开 API 产出新 COMPONENT/WIRE/LINE/ATTR 记录。
  - 边界与处置纪律：这解释了为什么手册允许『离线写 .esch2』但普通子代理只能靠手写 meta||body 行——不是子代理不努力，而是受守卫构件生成层缺失。
- **`c-3` 活页 ChangePlan / edit plan / edit apply 的通用 place-component（指定 LCSC/deviceUuid+坐标+姿态+位号）与自由 add-wire / add-flag / add-netlabel 受守卫执行 op**
  - 最小复现设想：纯离线校验复现设想（不改 src）：用 boardwise.core.changeplan.ChangePlan 构造 change.kind='place-component' 或 'add-wire' 并调用 ChangePlan.load/from_jsonable，必在 changeplan.py:1626 `if kind not in SUPPORTED_KINDS` 处抛 ChangePlanError；即便改试 kind='add-component'，cli.py:35204 限定须为 decap-required-caps 报告修复且 change 键闭白名单（changeplan.py:943）只准 kind/part/connections/recipeSource，无任意目标位姿+任意连线的 planner。bridge 原子 place_component+place_wire 可绕过此缺 op 但失去 moveblock 整组 after-proof 与原子性。
  - 边界与处置纪律：最小输入探针只需调用 ChangePlan 反序列化校验函数即可离线拿真实拒绝回执（本批未改任何 src）。
- **`c-4` 画布级通用 isolate_part / attach_part 与任意拆接执行器**
  - 最小复现设想：查 islandedit.py 公开函数签名只有 PresentationSpec 数据变换、返回结构/校验结果，不产生 PlanChange/ChangePlan，也不被 edit apply 分派（cli.py:40322-40330 分派表无 isolate/attach 分支）。
  - 边界与处置纪律：文档 docs/draw-agent-assets.md:148,177,272 已自证；本批代码行号复核一致。

### 5.4 与 c 严格分开：工具侧 ⑦ 实现故障 / 文档-代码不同步候选（本批只实测复现，零 `src/` 改动）
- audit-page 内部 T 接漏并（.esch2 并查层未把端点落在同组另一段内部的 T 合并，LayoutPlan 层 _segment_links 正常）：本批最小 2 段正反例已在 HEAD cfd112e9 复现，证据 probe_evidence/03_eprj3_audit_and_t_junction.json。按总纲七桶归因属工具侧⑦实现故障候选，不是 c 缺画法操作；丙校准已走 §0.3 前两步（docs/verification/ref-calib-1226/REPORT.md:133-138），是否批窄域修复仍待岳裁，本批零 src 改动。
- audit-page 负 y 直接和正 sheet box 比较报 outside-sheet、只认 Designator/Value 漏 Name 值字及隐藏旗名误报（eprj3gen.py:1938 与 :1079，丙校准 REPORT:137 与本批负 y 探针均复现）：同属自检尺口径实现问题，不应让画图子代理靠改图迁就错误坐标比较。
- lcedaapply.py 空 baseline 直接跳过页 census 比对（:2095-2096），而 draw-agent-assets.md:187 / draw-development-process.md:94 仍写「只接受空 baseline」：代码已支持非空 baseline 经 _project_official_sections 投影比对（:2113-2141），属文档与代码不同步（a）+ 空 baseline 保护语义需使用者知情（b）。

## 6. 四个直接回答子代理最容易猜错的具体问题

### 6.1 `eprj3gen` 到底是什么（能不能给它器件+坐标+旋转+折点生成 `.esch2`？）

- 实测 `inspect` 公开函数只有 8 个（行号均为本 HEAD 实读）：`render_esch2_text`（`src/boardwise/engines/eprj3gen.py:264`）、`sync_flag_name_attr`（:354）、`audit_grid5`（:571）、`snap_to_grid5`（:599）、`ensure_flag_library_blocks`（:714）、`conservative_text_box`（:889）、`plan_label_placement`（:1196）、`audit_esch2_page`（:1813）。模块首行 docstring 自述：`Offline post-processing and Gate-1 self-audit`。
- **结论：只做同步/规范化与 Gate 1 检查，不做从坐标生成 `.esch2`**。`render_esch2_text` 名字像「生成器」，实测只是把 `sync-flags`/`snap-grid` 已写好的 `payload["text"]` 字符串原样取出（对 `records` 输入抛 `TypeError`，回执在 `probe_evidence/04`）。
- `plan_label_placement` 的输入合同（`eprj3gen.py:1206-1228` docstring 实读）：每个 request 是 `{"id","text","kind":"stub"|"bus","tip":(x,y),"side":"left"|"right","carrier":wire_id,...}`；obstacle `wires` 要 `{"id","segments"|"points"}`、`bodies`/`refdes_boxes` 要 `{"id","box"}`。本批第一次随手传 `{"net","anchor"...}` + 裸元组 wires 得到 `empty-label-text` 和 `wires:0`——**未按 docstring 传键就会静默退化**，后按 docstring 传 `{"text":"SIG1","kind":"stub","tip":(200,300),"side":"left"}` 语义实测成功返回 `status="placed", x=200, y=305, align="RIGHT_BOTTOM"`。它的输出只是 `boardwise.eprj3LabelPlan/1` JSON 建议，**不会替你写进 `.esch2`**。

### 6.2 已有 page 上「受守卫新增一个器件并连线」到底支持还是缺 op（精确类名与行号）

- **`edit` / `ChangePlan` 层：缺通用 op（c）。** `PlanChange`（`src/boardwise/core/changeplan.py:768`）用 `kind` 六选一（`SUPPORTED_KINDS` 在 `changeplan.py:142`）而非通用 op 列表。相关数据类与字段（全部实测从类定义读取，完整字段表在 `tool_matrix.json` 与 `probe_evidence/06`）：
  - `PlanPart`（`changeplan.py:337`）：`lcsc, value, footprint, designator, role, x, y, rotation` —— 这是给修复配方用的 part 描述，但 `add-component` 的 `change` 闭键是 `('kind','part','connections','recipeSource')`（`changeplan.py:943`），连接 `PlanConnection`（:362）字段 `pin, net, kind, detail, to, designator, to_pin` 中 `CONNECTION_KINDS = label/power-flag/wire`；它的 planner 是 `cli.py:35167 _cmd_edit_plan_add_component`（只接 `--report` + `--lcsc` 的 `decap-required-caps` 配方），落点不是 Agent 传的任意 `x/y`。
  - `PlanWireOp`（`changeplan.py:423`）：`primitive_id, kind='redraw', net, points_before, points_after` —— 服务 `move-block` 重画**既有**导线 id，不是无原线 `primitive_id` 的任意新拉线 op。
  - `PlanDrawPart`（:547）/`PlanDrawWire`（:614）/`PlanDrawFlag`（:690）：只出现在 `change.kind='draw-module'`（由 `draw plan` 从编译 LayoutPlan 生成），执行入口是 `boardwise draw apply`（bridge 通道）或内部 `LcedaApplier.execute_plan`（官方 CLI invoke 通道）。
  - `PlanAttributeMove`（`changeplan.py:630`）：字段 `owner_kind, spec_id, wire_index, role, x, y, rotation, align_mode, move_version, value_visible`，是 `change.attribute_moves` 里的行，**不是** `PlanChange.kind='attribute'`，也不创建新 ATTR。
- **`LcedaApplier` 层（`src/boardwise/engines/lcedaapply.py`）**：`LcedaApplier` 类在 :1520，`execute_plan` 在 :1847。`WRITE_ACTIONS`（:98）仅 `sch.place_component`、`sch.place_wire`、`sch.place_power`、`sch.place_netlabel`（加 `sch.doc.save`）；`build_source`（:1117）只按封闭模板生成 JS。它只收 `draw-module`（:2026）、拒 `attribute_moves`（:2035）、拒 `value_key`/`value_visible` 写（:2049），**没有公开 CLI verb**。baseline 逻辑以代码为准：空 baseline 在 :2095-2096 直接 `return`（跳过比对），非空 baseline 在 :2113-2141 走 `_project_official_sections` + `drawapply.guard_problems`。

### 6.3 `sync-flags` 是换旗吗？`PlanAttributeMove` 呢？

- `sync-flags` **不是换旗**，只把已识别旗的 `Name` ATTR 写成显式绝对坐标与对齐（GND `(fx,fy-25) CENTER_MIDDLE`、Power `(fx,fy+15) CENTER_BOTTOM`），不改网名、不改 `parentId`、不换符号。换旗只在 `moveblock` 700T 的 netflag replacement（`delete+place_power`，要求同 net/to/rotation/glyph 且唯一）或手工 bridge `sch.delete_primitives` + `sch.place_power` 里存在，后者不受 moveblock 整体 proof 保护。
- `PlanAttributeMove` / `sch.move_attribute` 只挪已有 ATTR 的位置/旋转/对齐/重复名可见性，**不能改属性值**（改值用 `sch.set_component_attribute`），也**不能新建电气标签**。

### 6.4 官方 LCEDA CLI 与 bridge 的分工（避免凭名字选错通道）

| 通道 | 本质 | 能读 | 能写原理图吗 | 证据与边界 |
| --- | --- | --- | --- | --- |
| `boardwise bridge`（`bridge call` / `draw apply` / `edit apply`） | 本仓 loopback daemon(61190) + 编辑器内 connector 扩展（`.eext`） | `doc.list`/`sch.readback`/`sch.geometry`/`sch.component_pins`/`sch.netlist`/`export.render` 等 | **能**，经白名单动作（`sch.place_*`/`move`/`delete`/`attribute` 等）；有 daemon 风险档（create/dangerous 需 `confirm:true`）、写工程白名单（默认 `test v4`）与 R1–R3 | 本批只离线跑 `bridge --help`（exit 0），零连接。来源：`docs/bridge.md`、`src/boardwise/bridge/protocol.py` |
| `boardwise lceda`（`src/boardwise/lceda_cli.py`） | 官方客户端内置 CLI 的**封闭只读适配器** | `status`/`preflight`/`drc`/`netlist`（固定 Protel2）/`render`（原生 PNG） | **不能**（`--help` 实测仅这 5 个子命令；`lceda_cli.py:1-14` 明确不暴露任意 JS `invoke`） | 岳 2026-12-07 裁为只读主通道（`docs/handoff.md:36`）；历史真机证据在 `evidence/lceda-cli-*/`（本次未重跑） |
| 官方原生 `lceda-pro.exe`（直接外部调用） | 同一二进制内建 CLI：命令树有 `open`/`session`/`invoke`/`doc`/`format validate` 等 | `doc` 族查 API/格式参考、`format validate` 离线校验 | 原生 `invoke --session <id> --code <JS>` **技术上能**在 session 里调任何 `eda.*` API 写图元/建工程，但**不经 boardwise ChangePlan/moveblock 守卫**；boardwise 未把它包成公开写命令（只有内部 `LcedaApplier` 用了封闭模板） | 静态核 `D:/lceda-pro/resources/app/app.js` 与 `api-types.d.ts`（`probe_evidence/07`）。`open` 需在线 session 且只开已存在路径；`format validate` 离线 |

## 7. 实测命令与关键退出码原文汇总

以下全部命令都在任务 worktree `E:/boardwise/.tmp_wt/draw-gen-s1-g02` 内以 `E:/boardwise/.venv/Scripts/python.exe` 运行；boardwise CLI 一律前置 `$env:BOARDWISE_NO_AUTO_DAEMON='1'`（Python 子进程 env 同步设置），探针临时输入输出只写 `.tmp_g02_probe/`（行内路径，不入 git）。

| 实测命令（省略公共解释器前缀 `E:/boardwise/.venv/Scripts/python.exe -m boardwise.cli`） | 退出码 | 关键输出/差异原文 | 精选证据位置（相对本目录） |
| --- | --- | --- | --- |
| `<19 条 --help，清单见 probe_evidence/01_cli_help_contracts.json>` | 全部 `0`（19/19，单条 280–5307ms） | `edit plan` 帮助明写 `--insert` 仅 `rc-lowpass`/`divider`、`--report` 需 live editor；`draw compile` 帮助明写 Nothing here touches the editor；`lceda` 仅 `status,preflight,drc,netlist,render` | `probe_evidence/01_cli_help_contracts.json` |
| `boardwise bridge --help` | `0` | 离线打印全动作表（含 `sch.doc.new` create 档、`sch.place_*`、`sch.delete_primitives` 等）；`bridge call` 参数 `--action NAME [--params JSON]` | `probe_evidence/01_cli_help_contracts.json`、`07_bridge_and_official_actions.json` |
| `boardwise draw v4-facts --help` 与 `boardwise draw propose --help` | 均 `0` | `--out-profiles` 原文：`requires --profiles; does not re-measure text geometry`；`v4-facts` 离线只读 `.eprj3` folder | `tool_matrix.json`（`probeCommandIndex` 与 d2） |
| `draw eprj3 sync-flags <probe_flag_ok.esch2> --out <results/sync_b.esch2> --json <results/sync_b.json>` | `0` | `summary={'checked':1,'updated':1,'unchanged':0,'skipped':0}`；`c-gnd` Name 由 `(null,null,None)` 改为 `(240.0,275.0,'CENTER_MIDDLE')` | `probe_evidence/02_eprj3_sync_and_grid.json` |
| `draw eprj3 sync-flags <probe_page_a.esch2> --out <同一文件>` | `2` | `resolves to the input page itself ...`；输入 SHA 未变 | `probe_evidence/02_eprj3_sync_and_grid.json` |
| `draw eprj3 sync-flags <手写简化旗页> --out <new>`（对照） | `0` | `summary={'checked':0,'updated':0,'unchanged':0,'skipped':0}`，Name 仍 `x=null,y=null`（旗未被识别） | `probe_evidence/02_eprj3_sync_and_grid.json` |
| `draw eprj3 grid-audit <probe_page_a.esch2> --json <grid.json>` | `1` | `summary={'step':5.0,'checked':8,'offGrid':2}`，报 `off-grid-5` | `probe_evidence/02_eprj3_sync_and_grid.json` |
| `draw eprj3 snap-grid <probe_page_a.esch2> --out <snapped.esch2> --json <snap.json>` | `0` | `summary={'step':5.0,'checked':8,'changedFields':2,'changedRecords':1}`；输入文件 SHA 不变 | `probe_evidence/02_eprj3_sync_and_grid.json` |
| `draw eprj3 audit-page <probe_page_a.esch2>`（无 `--expected-nets`） | `1` | `ok=false`、`expectedNetlistChecked=false`、`issueCounts={'off-grid-5':2}`、`flagName={'checked':0,'skipped':[]}` | `probe_evidence/03_eprj3_audit_and_t_junction.json` |
| `draw eprj3 audit-page <probe_page_a.esch2> --expected-nets <expected_nets_a.json>` | `1` | `expectedNetlistChecked=true`、`net-member-mismatch:2` + `off-grid-5:2` | `probe_evidence/03_eprj3_audit_and_t_junction.json` |
| `draw eprj3 audit-page`（同 `wg` 两段内部 T 页，期望 `VCC_3V3=[T1.1,T2.1]`） | API 返回（`ok=false`） | `nets={'NET1':['T1.1'],'NET2':['T2.1']}`，报 `net VCC_3V3: missing ['T1.1', 'T2.1'], extra []`；共享端点对照组 `nets={'NET1':['T1.1','T2.1']}`（同一网） | `probe_evidence/03_eprj3_audit_and_t_junction.json` |
| `draw eprj3 audit-page`（负 y 页）与正 y 标题栏位置页 | API 返回（`ok=false`） | 负 y：`placement anchor (135, -555) lies outside sheet (0.0, 0.0, 1200.0, 700.0)`；正 y：`title-block-intrusion`（标题栏 `[490,10,1190,190]`） | `probe_evidence/03_eprj3_audit_and_t_junction.json` |
| `render_esch2_text({'records':[1]})`（Python API） | 抛异常 | `TypeError: payload does not carry serialized .esch2 text (pass the page as record-stream text, not a record sequence)` | `probe_evidence/04_eprj3_apis_and_preview.json` |
| `plan_label_placement`（合规 `text/kind/tip/side` 请求） | API 返回 `ok=true` | `status='placed'`, `x=200`, `y=305`, `align='RIGHT_BOTTOM'`, `box=[183.708928,305,200,315]` | `probe_evidence/04_eprj3_apis_and_preview.json` |
| `render_schematic_svg`（两个实际 `.esch2` 样本） | 抛 `ValueError`（拒绝回执实测） | 样本 1：`unresolved source placement or ambiguous sheet frame`；样本 2 `tests/fixtures/eprj3_synth/sch/Schematic1/P1.esch2`：`source sheet requires declared Width and Height` | `probe_evidence/04_eprj3_apis_and_preview.json` |
| `draw compile --circuit tests/fixtures/mcu_synthetic/circuit.json --presentation .../presentation.json --profiles .../profiles.json --out <预建目录> --json <目录/result.json>` | `0`（wall 17.212s；首轮未预建目录 exit `5`） | `ok=true`、candidates=1、`route='automatic'`；`delivery.ok=false, status='unverified', visualReview='required', scope='single-module'`；P1–P4 全 `unverified`。首轮 exit 5 stderr：`draw compile does not create output directories; give a path in a directory that exists` | `probe_evidence/05_draw_compile_offline.json` |
| `draw compile --circuit tests/fixtures/rc_replay/inputs/ascii.circuit.json --presentation .../t0.presentation.json --profiles .../profiles.json`（目录预建） | `0`（wall 2.791s） | `ok=true`、candidates=1；`delivery.ok=false, status='unverified', visualReview='required'` | `probe_evidence/05_draw_compile_offline.json` |
| `boardwise edit plan`（裸跑，`BOARDWISE_NO_AUTO_DAEMON=1`） | `2` | `boardwise edit plan: nothing to plan from — pass --file (re-run a rule over a snapshot), --report (repair a checkup finding), --insert (a template) or --move (a block delta)` | `probe_evidence/06_edit_changeplan_lcedaapply.json` |
| `boardwise edit plan --move --work-order <bad_wo.json> --designators R1 --dx 5 --dy 0` | `5`（bridge 前拒） | `--work-order ...: schema is 'wrong'; expected 'boardwise.agent-adjusted-move/1' ...` | `probe_evidence/06_edit_changeplan_lcedaapply.json` |
| `boardwise edit apply <offline_plan_v2.json>`（最小 ChangePlan 探针尝试） | `5`（`ChangePlan.load` 字段校验先拒） | `target.dx must be a number in canvas units, got None`——未走到 `cli.py:40232` offline-layout 闸；后者按 `仅代码存在` 记账（`cli.py:40225-40242` 在 `_open_cli :40303` 前） | `probe_evidence/06_edit_changeplan_lcedaapply.json` |
| `draw lint --snapshot tests/fixtures/ch340_p1_geometry.json --json <lint_real0.json>`（不带 netlist/render/bodies） | `0` | `exitCode=0`、`predicates={L6-wire-crossing:1,L8-flag-orientation:6}`、`skipped=['L12-two-pin-same-net','L12-ground-supply-pin-short','L12-ground-flag-absent-from-netlist','L11-part-overlap']` | `probe_evidence/09_draw_lint_replay.json` |
| `draw lint --snapshot <空 geometry json> --json <out>` | `2` | `the snapshot has no geometry to inspect: no component, no wire point and no sheet frame — an empty model is no...` | `probe_evidence/09_draw_lint_replay.json` |
| 官方 `D:\lceda-pro\lceda-pro.exe --help` / `format validate ...`（三轮：继承环境变量 Popen；clean-env Popen；clean-env Start-Process 文件重定向） | 见右 | 轮 1：三条 20s `TimeoutExpired`（岳 5 PID 事后健在）；轮 2：四条 `exit=1`、耗时 14.358/2.246/1.733/9.271s、`stdout='\r\n'`、`stderr=''`（岳 5 PID 于窗口内 12:19:58 退出）；轮 3：`Start-Process` 三条 0.31–0.42s 记 `timedOut=true, rc=-999`、out/err 0 字节。按任务书「不反复重试」停测 | `probe_evidence/08_official_cli_probes_and_incident.json` |

## 8. 证据边界、未做项与给后续批次（G03/G04/G06–G11）的最小交接

### 8.1 本次明确未做（不虚报）
- **未做任何真机写、bridge 连接、GUI 控制、联网拉库或全量 pytest**；`add-component`/`patch-pin`/`insert-subcircuit`/`draw apply`/`LcedaApplier`/`sch.move_attribute`/`export.render`/Protel2 的活页执行均为 `仅代码存在` 或注明历史证据路径的 `历史真机已验`，没有把 `--help` 或单测当成本批真机闭环。
- **未拿到本机本次官方 `lceda-pro.exe format validate` 的成功 JSON 回执**：受 `ELECTRON_RUN_AS_NODE` 与 GUI 子系统 stdout 捕获影响未取到，且第 2 轮探针窗口伴随岳原 GUI 退出事件后按纪律停测；该项严格记 `有历史离线证据未重跑（本批尝试受阻）`。
- **未修改任何 `src/`、`tests/` 或共享文档**；c 类缺口与 ⑦ 自检尺缺陷只登记复现设想与已实测回执，不提议在本阶段扩编译器或手搓平行格式。

### 8.2 给 G03 差距分析与 G04 作业 SOP 的输入建议（只涉及流程/输入准备/用法，不扩引擎）
- **白纸第一公里的现实选择必须如实写进流程**：在 `.eprj3` 容器与 `.esch2` 构件没有受守卫离线生成器（c-1/c-2）的今天，若子代理直接手写 `.esch2`，SOP 至少要给它一份**最小可过 `_net_markers`/库引用/sheet/名称合同的检查清单**（否则会出现 `sync-flags` `checked=0` 静默漏过、`render_schematic_svg` 抛 `source placement` 错、`format validate` 因 `CANVAS`/引用报错），并明确：手写 `.esch2` 仍受 AGENTS §0.3「禁止手搓平行格式」红线的约束，不能把研究探针写成绕过闸的生产格式。
- **在活页路径上，今天唯一能公开受守卫地把多器件+多导线+旗落进页的是 `draw-module`（`draw plan`/`draw apply`）**：因此 C1 初稿若走活页，前置必须备好（i）已存在的目标工程/页骨架（`open` 已存在工程或经岳授权在隔离工程 `sch.doc.new`），（ii）冻结的 `CircuitSpec`/`PresentationSpec`（含 LCSC 与显式 NC/未提及脚区分），（iii）真机实测过的 `SymbolProfile` 来源。缺 profile 时按 SOP 如实记 `blocked`/`needs_user_decision`，禁拿仓库测试 profile 冒充已校准 profile 落真机。
- **修图阶段（C2/C3）严格走 `agent-adjusted` 与窄 op 的真实白名单**：`move-propose`/`moveblock` 处理已有件移动/窄旋转/附件与显式路径，`PlanAttributeMove` 挪字，`sync-flags` 只修旗名坐标；遇到「要新加一个任意器件/新拉一条任意连接线」时明确知道 `edit` 没有通用 op，要么并入整模块 `draw-module` 计划，要么按 c-3 最小复现走 §0.3 报批，严禁用 `place_text` 假充网络标签或靠裸 `bridge call` 手拼后宣称过了 moveblock 后置闸。
- **自审与验收 SOP 必须写死的 5 条读数纪律（本次实测支撑）**：
  1. `audit-page` 必须带 `--expected-nets`（看 `expectedNetlistChecked=true`），且在内部 T/y 坐标/Name 口径修复前，对内部 T 拓扑要把 `audit-page` 的 `net-member-mismatch` 与独立逐脚连通尺/宿主 Protel2 交叉核对，不能只看它一家的假红或假绿。
  2. `sync-flags`/`snap-grid` 除了看 `exit=0`，必须看 `summary.checked` 与 `skipped`（防 `checked=0` 静默没动）。
  3. `draw lint` 必须带 `--netlist`（及 `--render`/`--bodies`）并断言 `skipped` 为空才准报 `0E/0W/0I`。
  4. `draw compile` 把 `ok` 与 `delivery.ok`/`visualReview` 分开报，并预建输出目录。
  5. 官方 CLI 调用一律净化 `ELECTRON_RUN_AS_NODE`/`LCEDA_RUN_AS_NODE`、用受控文件重定向并设进程树超时清理，**绝不**为了跑 CLI 而在有用户 GUI 现场时并发启动未经隔离验证的第二实例（本次 0.1 教训）；涉及真机一律走 `bridge-real` 全局锁与岳重新确认的窗口授权。

## 9. 交付物与自检

- `tool_matrix.json`：机读矩阵（5 域 28 项能力、top 8、top 5、a/b/c 分类与 c 类最小复现设想、全部探针退出码索引）。
- `probe_evidence/01_cli_help_contracts.json` … `09_draw_lint_replay.json`：筛选后的只读证据 JSON（命令、参数、退出码、关键回执原文、源码行号）。
- 自检：两个主 JSON 与 9 个证据 JSON 均通过解析；`tool_matrix.json` 中引用的所有 `probe_evidence/*.json` 文件存在；关键源码行号由生成脚本按当前 HEAD 文件内容匹配断言定位；`REPORT.md` 零 Markdown 链接（路径全行内代码）。
