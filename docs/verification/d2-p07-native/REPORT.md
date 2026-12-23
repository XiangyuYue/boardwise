# D2 P07 原生整页三关实测报告（霍尔 VOUT 串联链）+ 光耦 b143ade 台账移交

> 批号 `d2-p07-native`；任务分支 `task/d2-p07-native`；worktree `E:\boardwise\.tmp_wt\d2-p07-native`；`base_sha=9beb6a2078092e3c556738575c7e2d311b64555f`。
> **结论边界**：本报告只交实现者实测的机器与回读事实。Gate 1（自审/机器 lint）与 Gate 2（逐脚连通）在原生真机页上全部通过；**Gate 3（视觉关）不由实现者签字**——视觉自审/独立视觉待主代理独立上下文凭据（实现者仅做落图前 sanity 亲看并在下方如实描述，不记为独立视觉 `PASS`）。

## 1. 背景与光耦不重复落图说明

- `tasks/draw-line.md` 旧行写「D2 光耦/P07 原生整页三关仍未做」。本轮核查证实：**6 件隔离光耦已完成原生三关**并合入 commit `b143ade`（页 `4b4a637a79066b0d`，`/test v4` 独立 `Board5`/`Schematic6`），证据在 `docs/verification/parity-isolated-opto-1223/`：`compile ok=True`、lint `0/0/0` 且 `skipped=[]`、导出 `.epro2` 经 `_parse_archive` `14/14 partitionOK`、实时 Protel2 14 脚精确一致、原生 SVG 并查集证原副边铜域零交集、3 个 pytest 变异先红后恢复绿、独立视觉报告 `VERDICT: PASS`；其记账为「上游显式声明后 `automatic` 编译 + 4 处地脚 `agent-adjusted` 受守卫修正」。本批**没有重复落图光耦**。
- 本批完成真正剩余的 **P07 原生整页三关机器与回读验证**。原始 `p07-inline-1222/input_declared.json` 用合成占位 `IC1`/`RES`（无真实 LCSC、无校准文字锚）且只画单脚 `OUT`，不能直接上真机；本批用真实霍尔传感器 A3144 的供电、接地与 `VOUT` 输出串联负载支路物理电路表达，走生产受守卫 `preflight → compile → plan → apply` 链。

## 2. 新建页身份、R1–R3 与未触碰既有页证明

| 项 | 实测值 |
| --- | --- |
| 工程名 / `projectUuid` | `/test v4`（`focusedProject.name`） / `1ea6af15c2b1bd8132b46a0648d4e149ced21066c4a6650bbffd40dc5e286a5b` |
| 身份一致性 | `sys.identity` `consistent=True`（`consistentBasis=project-uuid`），写前、plan 前、apply 前、保存后均重新核验 |
| 新建页 `pageUuid` | `2e2aa107ff1f4ba7` |
| 所属 `schematicUuid` / 原理图名 / 页标签 | `e5fda5bc45dc38c8` / `Schematic2` / 页标签 `P18` |
| 创建调用 | 脚本内一次 `sch.doc.new {"name": "D2_TEST_P07_1223", "confirm": True}`（宿主 pit 24 页名由宿主分配，`name` 仅用于无图档情形；全程只成功新建这 **1** 张页） |
| 新建页落图前普查 | 实时 `sch.geometry`：`parts=0, wires=0, flags=0`；`plan` 普查行 `page 2e2aa107ff1f4ba7 · 0 part(s), 0 wire(s), 0 flag(s)` |
| 新建页落图后普查 | 实时 `sch.geometry`：`parts=3, wires=5, flags=3` |
| 全工程原理图页数（导出模型页 UUID 集合） | 前 `11` → 后 `12`（`modelPageCountDelta=1`）；`addedPageUuidsAcrossProject=["2e2aa107ff1f4ba7"]`，`removedPageUuidsAcrossProject=[]` |
| 11 个禁写页 UUID 保护 | `d87d88fe7344edee`, `ebcec80076a7659e`, `a421cf35fc570343`, `e324a56e98e5a653`, `4de22e20fbe52bcb`, `d67cc69a7e0c0a1e`, `77e062b7f4aa9113`, `e8516dcaf2bf1d34`, `ae45e482ff90bcee`, `e980ada0cfac9755`, `4b4a637a79066b0d` 全部硬编码进 `FORBIDDEN_PAGE_UUIDS`；每次 focus/plan/apply 前代码硬断言目标页不在名单且 live 焦点页 == 新建页 UUID 且 `plan.target.pageUuid` == 新建页 UUID；11 页落图后仍全部在册 |
| 11 个禁写页前后不变核验 | 基于锁内前后两次 `sys.get_project_file` 导出 `.epro2` 经生产 `_parse_archive` 解析：11 页 `componentCount` 全部不变（`11/11`）、具名网（非 `NET<n>`）分配 diff 全部 `0`（`namedNetAssignmentDiffCount=0`）、结构指纹 SHA-256 全部不变（`allForbiddenModelFingerprintsUnchanged=True`）。详见 `census_audit.json` |
| `NET<n>` 原始标签平移披露 | `totalRawAutoNetNumberLabelShiftedPinCount=74`（其中 7 个页部分脚数变化）。原因：`_parse_archive` 给全工程无名铜网分配全局 `NET<n>` 自动名，本批新增的 `OUT`、`MID` 两条无名实线铜网占用 2 个自动号槽，后续 `NET<n>` 序号整体平移（如 `NET14→NET16`）。逐字段 diff 核实 `record_id`/`part_id`/旋转/镜像/`value/lcsc/mpn`/器件数改动均为 **0**，具名网分配改动 **0**，引脚同网连接分区改动 **0** |

- 所有访问 61190 daemon / 编辑器的调用全部包在 `swarm_task.py lock-run --repo E:\boardwise --name bridge-real` 内执行；环境设 `BOARDWISE_NO_AUTO_DAEMON=1`，**从未** kill/restart daemon、**从未**运行 `bridge start`、未删除任何图元或页面。
- 锁外离线后处理（`--assemble-local-only`、`postprocess_audit.py`、`protel2_audit.py`）不连 bridge。桥接会话均 `client.close()` 正常关闭，主仓 daemon 保持原样运行。

## 3. 输入电路、校准 profile 与 PresentationSpec 声明

### 3.1 CircuitSpec（`inputs/circuit.json`）

- 器件：
  - `U1`：A3144 霍尔传感器（`symbolRef: "HALL"`, `lcsc: "C18221460"`, `mpn: "A3144"`, `value: "A3144"`），脚 `1 VSUP`（left）、`2 GND`（down）、`3 VOUT`（right）。
  - `R1`、`R2`：`R0603` 1k（`lcsc: "C21190"`）。
- 4 网：
  - `OUT`（`signal`）：`["U1.3", "R1.1"]`（2 脚）
  - `MID`（`signal`）：`["R1.2", "R2.1"]`（**严格私有中点 2 脚**）
  - `VCC_5V`（`power`）：`["U1.1"]`（电源旗标表达；电源轨单脚网不是单脚信号悬网）
  - `GND`（`gnd`）：`["U1.2", "R2.2"]`（地旗标表达）
- `nc: []`（无 NC）：`U1` 的 1/2/3 脚全部接入网络，7 个物理引脚全部入网，无单脚信号网。

### 3.2 profiles（`inputs/profiles.json`，只从已实测文件合并）

`scripts/prepare_inputs.py` 机器断言合并：
- `HALL`：来自 `evidence/doorlock-direct-profiles/profiles.full.json`（`test V4` 实测，`pins` `1[-50,0] left`、`2[0,-30] down`、`3[50,0] right`，`body=[-40.5,-20.5,40.5,15.5]`，`texts` reference `(-41.7,19.5)` / value `(-41.7,-40.5)` 非空；`poses` 只有 `{rotation:0, mirror:false}`，故 U1 全程锁 rot 0 不落未测姿态）。
- `R0603`（`texts` 6 条实测文字锚）、`PWR-VCC_5V`、`PWR-GND`：来自 `E:\boardwise\docs\verification\isolated-opto-landing-1222\inputs\profiles.json`（`/test v4` 实测旗/阻 profile；`pins=[]` 的 pinless 旗 profile 无 `texts` 属其既有合同）。`PWR-VCC_5V` 与 `docs/verification/pwr-vcc-profiles-1222/pwr_vcc_measured_profiles.json` 做了逐字段相等断言（`assert pwr_vcc == vcc_alt` 通过）。无手编脚位或文字锚，`min_text_gap=5.0`（非 0）。

### 3.3 按 `boardwise-draw` §2 的三条声明理由

1. **功能理由**：`hall_out` 单一功能岛（`core: U1`）——霍尔传感器供电接地与 `VOUT` 经 `R1` 串联、`R2` 下垂到地的分压/输出负载支路同属一个信号调理功能单元；`R2` 是串联链的第二段（下拉/负载），不为布局方便拆岛。
2. **空间/信号关系**：`VOUT` 在 U1 右侧右向出脚，串联链向右展开；`R1` 横放在 `U1` 右侧同一水平线，`MID` 从 `R1` 右端 L 弯向下进入竖放 `R2` 顶部，`R2` 底部向下接本地地旗；`VSUP` 在左侧左向出脚接左侧电源旗，`GND` 下向脚接本地地旗。整个功能岛内部全是短铜直连，`MID` 无第三脚，**无跨岛铜线需求、无跨岛标签需求（实测 `labels=0`）**。
3. **预期图形结果**：左 `VCC_5V` 旗引线接 `VSUP` → 中间偏左 A3144 本体 → 右侧一根水平直铜进横放 `R1` → `MID` 一次 90° 下折进竖放 `R2` 上端 → 竖直短线下挂本地 GND 旗；U1 自身 `GND` 另挂一面本地地旗，不拉全板地母线。每根折线首段沿引脚自身朝外轴直出（S-22），位号/值全水平、不压线不压本体，避开标题栏。

### 3.4 为什么最终用 `mainPaths` + 上游显式座位而不是 `seriesBranches`（离线实测交代）

- `p07-inline-1222` 的 `_inline_series_direction` 窄合同硬条件含「**宿主单脚、3 nets、除 `modules`/`series_branches`/`side_preferences`/`label_policy.high_fanout` 外无额外键**」。真实 A3144 有 3 个脚（VSUP/GND/VOUT），加上 `VCC_5V` 电源轨共 **4 网**，因此 `_inline_series_direction` 按合同 **abstain（返回 None）**，`seriesBranches` 回退到旧竖臂模板。
- 离线实测回退候选（`compile ok=True` 也不收）：`R1(175,670,rot270)`、`R2(175,590,rot270)`，`OUT` 线从下方 `(205,690)→(205,730)` 竖直进 `U1.3` 右向脚（违反 S-22），`U1.2` 被拉到 130 单位横线共旗；且 `R0603` 在 rot270 时 `native-attr` 两条 10 单位高文字行上下贴边，实测 `min_text_gap=0.0`（源码 `readability._min_text_gap`：`UNMEASURED=-1`，这里的 `0.0` 是文字盒贴边而非未测量，§0A 仍禁带 `min_text_gap=0` 落图）。
- 给 `seriesBranches` 臂件写 `userLocks` 则被编译器硬拒：`GrammarFailure(category='layout-unsat', detail="... R1 carries an engineer origin lock ...")`。
- 按任务书 ④ 允许改 `mainPaths` 等合同字段重编与 §0A「不改网表、不删供电脚凑窄合同」，最终 `inputs/presentation.json` 使用以下**全部上游显式声明字段**：
  - `modules: [{"id": "hall_out", "core": "U1", "parts": ["U1", "R1", "R2"]}]`
  - `mainPaths: [{"id": "vout_main", "chain": ["part:U1", "net:OUT", "part:R1", "net:MID", "part:R2"]}]`
  - `userLocks`（模块相对座位，`scope` 默认 `module`，不含绝对页面坐标）：`U1(100,500,rot0)`、`R1(210,500,rot0)`、`R2(250,460,rot270)`——HALL 严格保持实测 rot 0；
  - `flagShareGroups: [{"net": "GND", "groups": [["U1.2"], ["R2.2"]]}]`（两支路各自本地地旗，不拉地母线）；
  - `textPlacement: "native-attr"`、`partTexts: {"R1": "above", "R2": "below"}`（消掉竖放文字贴边）、`sidePreferences: {"input": "left", "output": "right", "power": "left", "gnd": "bottom"}`、`labelPolicy: {"highFanout": "wire"}`。

### 3.5 记账类型：`automatic`（上游显式声明后编译，非零声明自动 propose，无画布手调）

- `compile_report.json`：`route: "automatic"`、`mode: "automatic"`。
- 落图后**零**画布手调：没有做任何器件位姿、旗位、导线、文字的人工修改或单动作改图（除 `doc.open` 切页聚焦与只读回读/导出/渲染外，没有调用任何画布图元写接口）。plan 内 4 条 `attributeMoves`（`R1`/`R2` 的 `reference`/`value` 移至 `(202.5,529)/(202.5,515)/(262.5,462.5)/(262.5,448.5)`）是编译器按 `textPlacement: native-attr` 在 `draw plan` 生成的原生锚点移动、由受守卫 `draw apply` 执行，不是事后手调。
- 本批**不是**裸 `propose()` 零声明自动能力：裸 `P07_chain` 引擎会 abstain（已知事实），本批结果来自上游显式 PresentationSpec 声明后的 `automatic` 编译。

## 4. Gate 1：自审闸、落图与 lint 实测读数

| 阶段 | 命令/参数要点 | 实测读数 |
| --- | --- | --- |
| preflight | `boardwise draw preflight --project "test v4" --page 2e2aa107ff1f4ba7 --json preflight.json`（不带 `--page-box`） | `exit=0, ok=True`；真实 `pageBox=[0.0,0.0,1170.0,825.0]`；`keepouts=[[460.0,10.0,1160.0,190.0]]`；`identity.consistent=true`；`writeAuthorization.effective=["test v4"]`（daemon 默认白名单）；新页 0 件/0 线/0 旗 |
| compile | `boardwise draw compile --circuit ... --presentation ... --profiles ... --preflight preflight.json --out <local> --json compile_report.json`（带 `--preflight`） | `exit=0, ok=True`，候选 `1` 个，选中 index `0`；`geometrySha256=6d4a695d6fc2fbe765f23e79ae353c0c9a9656e669e7f7abf36ba5220d9131d6`；摘要行 `legality=0, findings=0, crossings=0, bends=2, wire_length=165 | ... min_text_gap=5 ...`（与离线同参候选几何 SHA 完全一致） |
| 落画布前额外离线候选门（`offline_gate_check.json`） | 官方 `readability.check`（带 preflight `pageBox`/`keepouts`）+ `test_p3_rail_stems._axis_stem_defects` + `derive_netlist` | 选中候选 `hardViolationCount=0`、`grammarFindingCount=0`、`s22Defects=[]`、`minTextGap=5.0`、`labelsCount=0`、`crossings=0`、`partitionOK=True`、`midPrivateOK=True`（`midGroup=["R1.2","R2.1"]`）、标题栏 keepout 相交 `0` |
| plan | `boardwise draw plan --circuit ... --presentation ... --profiles ... --preflight preflight.json --candidate 0 --page 2e2aa107ff1f4ba7 --project "test v4" --lcsc U1=C18221460 --lcsc R1=C21190 --lcsc R2=C21190 -o plan.json --json <local>` | `exit=0, ok=True`；`final="3 part(s), 5 wire(s), 3 flag(s); already-applied is decided by the plan's own postconditions at apply time"`；`plan.target.pageUuid=2e2aa107ff1f4ba7`（apply 前再断言等于新建页） |
| apply | `boardwise draw apply plan.json --page 2e2aa107ff1f4ba7 --circuit ... --presentation ... --profiles ... --project "test v4" --render ... --json ...`（**无 `--force`**） | 进程 `exit=0`，`ok=True`，`outcome="applied"`，`verification.ok=True`（live 差异 0 / canvas 差异 0），`save.ok=True`；新增 findings `newBySeverity={"ERROR": [], "WARN": [], "INFO": []}`，`forcedWarns=[]` |
| 保存状态 | `apply_summary.json` 的 `save` | `{"ok": true, "answered": {"saved": true, "savedVerified": false, "hostAnswer": true, "stateReadback": "unavailable"}}` → 如实记 **`save.ok=True` 且持久性 `saved_unverified`**（宿主无 close/reopen 状态回读能力）。保存后锁内重新 `doc.open` + `sys.identity` 一致后实时回读 Protel2/geometry，并 `sys.get_project_file` 导出 `.epro2` 经 `_parse_archive` 全部读到落图内容 |

注：生产 `draw compile` 的 `delivery.status` 恒为 `UNVERIFIED`（`delivery: UNVERIFIED — route automatic, visual review required`），本报告不改写该状态。

### 4.1 `draw lint`（全输入 replay，`skipped=[]`，L12 实际运行）

为给齐 `bodies/netlist/snapshot` 避免 L11/L12 无谓 skipped，离线 replay 传入 4 个生产输入：实时 `sch.geometry` 快照（`lint_snapshot.json` 留本地 evidence）、原生 `export.render` SVG、`sch.geometry` 实测 part bboxes（3/3 measured）、宿主 EasyEDA `sch.netlist`（L12 网表谓词实际执行）。

1. **本页 Unique ID 过滤网表（主报告 `lint_report.json`）**：
   - 命令：`boardwise draw lint --snapshot <local lint_snapshot.json> --render <local p07_native_final.svg> --bodies <local lint_bodies.json> --netlist docs/verification/d2-p07-native/lint_netlist_page_scoped.json --json lint_report.json`
   - 读数：进程 `exit=0`、报告 `exitCode=0`；**`counts = {"ERROR": 0, "WARN": 0, "INFO": 1}`，`skipped = []`（`skippedCount=0`）**；`netlist = {components: 3, pins: 7, nets: 4}`，`netlist.predicates = {"L12-two-pin-same-net": 0, "L12-ground-supply-pin-short": 0, "L12-ground-flag-absent-from-netlist": 0}`。
   - 唯一 1 条 INFO 原文：`L9-board-fill INFO placed content spans 210×110 of the 1170×825 sheet (2.4%) — the layout distribution is worth an eye before the page is called done`（阈值 `L9_FILL_RATIO=0.04`）。按 S-02「岛内密」/S-04「两脚件贴引脚旁边」不能为压整页 A4 填充率 INFO 人为拉大支路间距；**如实记为 `0E/0W/1I`，不称「0/0/0 全清」**。
2. **未过滤整份 `Schematic2` 网表对照（`lint_report_unscoped_fullschematic.json` 同步披露）**：
   - 宿主 `sch.netlist` 导出的是整个多页原理图 `Schematic2`（55 件 / 172 脚 / 50 网，含另外 8 张既有页）；源码 `drawlint.check_netlist_electrical` 对 `netlist.parts` 全表循环、不按 snapshot 本页过滤（光耦 `b143ade` 页独占 `Schematic6` 只有 1 页所以当时整份即本页）。
   - 直接喂入未过滤 55 件网表的读数：进程 `exit=1`，`counts={"ERROR":1,"WARN":0,"INFO":1}`，`skipped=[]`；唯一 ERROR 为 `L12-two-pin-same-net: netlist: JCAM501 puts pins 13 and 21 both on net GND ...`（`objects=["JCAM501","GND"]`）——`JCAM501` 是 `Schematic2` **其他既有页**上的连接器，不在本页（本页器件只有 `R13, R14, U15`，全页模型指纹未变已证）。
   - 页面过滤方法（`postprocess_audit.py`）：EasyEDA 网表 `components` 字典键即组件 `Unique ID`，只保留 `mapping.json` 中本页 3 件 `Unique ID`（`gge53/gge54/gge55`）的条目做深拷贝，**不改任何一个 `pinInfoMap` 的 `net` 值**，生成 `lint_netlist_page_scoped.json` 后重跑同一 `draw lint` 得到上面的 `0E/0W/1I, skipped=[]`。

## 5. Gate 2：保存后逐脚连通回验与错网负控（独立于 apply 自报）

### 5.1 保存后位号 / UniqueId 映射（§5C.2）

保存后 `doc.open` 重新聚焦新页并轮询 `sys.identity` 确认 `activeDocument.uuid == 2e2aa107ff1f4ba7` 且 `consistent=True`、等待 1.2s 后，从实时 `sch.geometry` 读 3 个 `part` 组件，按计划坐标/姿态匹配并取宿主 `UniqueId`，再与 Protel2 组件段 `Unique ID` 行交叉核对（`uniqueIdDesMatch=True`）：

| specId | plan 分配位号 | 保存后宿主位号 | 宿主 `UniqueId` / `Unique ID` | primitiveId | 宿主坐标 (x,y) rot | 位置匹配偏差 |
| --- | --- | --- | --- | --- | --- | --- |
| `U1` | `U15` | `U15` | `gge55` | `630a911e16504efe` | `(100, 500)` rot `0` | `0.0` |
| `R1` | `R13` | `R13` | `gge53` | `c05659437aacbb72` | `(210, 500)` rot `0` | `0.0` |
| `R2` | `R14` | `R14` | `gge54` | `e2116983bf54fb32` | `(250, 460)` rot `270` | `0.0` |

### 5.2 Protel2 按本页 Unique ID 过滤逐脚核对（`protel2_audit.json`）

实时 `sch.netlist {"type":"Protel2"}` 文本保存在本地 `E:\boardwise\evidence\d2-p07-native\p07_protel2.net`（同样含整份 `Schematic2` 的 55 个组件段、50 个网络段）。审计按 Protel2 组件段 `Unique ID` ∈ 本页 `{gge53, gge54, gge55}` 过滤本页位号集合 `{R13, R14, U15}`（`uidMappedDesignators=["R13","R14","U15"]` 与映射完全相等）：

- 汇总：`ok=true`；`netCountOK=4/4`；`pinPartitionAllOK=7/7`（`pinCountExpected=7`）；`uniqueIdDesMatch=true`；`multiNetPins=[]`（0 一脚多网）；`unwiredExpectedPins=[]`（0 未连线脚）；`ncTotal=0`（源电路 0 NC，无 NC 脚混网）；`distinctLiveGroups=4`（4 个源网映射到 4 个互不相同的宿主网，`OUT` 与 `MID` 不混）。
- 其他页同名网处理（§5C.5）：`GND` 在整份 Protel2 中另有其他页 15 个脚（如 `USB501.1` 等），全部记入 `nonPageMembersOnSameProtelNets.GND` 而不计本页 `extra`；本页 `GND` 分区严格只含 `{U15.2, R14.2}`。

| specPin | 宿主位号.脚（对应脚名） | srcNet | Protel2 宿主网名 | 本页实际同网成员组 | partitionOK |
| --- | --- | --- | --- | --- | --- |
| `U1.1` | `U15.1`（VSUP） | `VCC_5V` | `VCC_5V` | `{U15.1}`（配 `VCC_5V` 电源旗） | True |
| `U1.2` | `U15.2`（GND） | `GND` | `GND` | `{U15.2, R14.2}`（旗标汇聚） | True |
| `U1.3` | `U15.3`（VOUT） | `OUT` | `$9N3` | `{R13.1, U15.3}` | True |
| `R1.1` | `R13.1` | `OUT` | `$9N3` | `{R13.1, U15.3}` | True |
| `R1.2` | `R13.2` | `MID` | `$9N2` | `{R13.2, R14.1}`（严格 2 脚私有中点） | True |
| `R2.1` | `R14.1` | `MID` | `$9N2` | `{R13.2, R14.1}`（严格 2 脚私有中点） | True |
| `R2.2` | `R14.2` | `GND` | `GND` | `{R14.2, U15.2}`（旗标汇聚） | True |

### 5.3 生产导出 `_parse_archive` 与原生 SVG 铜域独立交叉复核

- 锁内保存后 `sys.get_project_file {"fileType":"epro2"}` 导出存本地 `live_export_after.epro2`（SHA-256 `3c73039e620c6a928ef3c3bd2a3c4f0f903e24d09c243b18ce1c7636bf8ff001`，`.epro2` 永不入库），生产 `cli._parse_archive` 解析后本页 3 件、7 脚 `modelPinPartitionAllOK=True`（`live_readback_summary.json` `modelAudit`）：`OUT`（模型网名 `NET1`）→ `{R1.1, U1.3}`；`MID`（`NET2`）→ `{R1.2, R2.1}`；`VCC_5V` → `{U1.1}`；`GND` → `{U1.2, R2.2}`。组件属性核对 `U1` MPN/值 `A3144`、`lcsc_part=C18221460`（见 `mapping`/模型记录），`R1/R2` 值 `1k`、LCSC `C21190`。
- 原生 SVG `<polyline c_partid="wire">` 独立并查集（`post_audit.json` `svgCopperAnalysis`）：共 **5 个铜连通域**——`{R1.1, U1.3}`（`OUT` 单铜域）、`{R1.2, R2.1}`（`MID` 单铜域）、`{R2.2}`（本地地旗引线）、`{U1.1}`（电源旗引线）、`{U1.2}`（本地地旗引线）；**跨网共享铜域数 `0`**（`crossNetCopperShortCount=0`）、信号网单铜域 `OUT=True, MID=True`、3 面旗连接锚点全部落在导线上（`allFlagAnchorsOnCopper=True`）。原生 SVG 非正交导线边数 `0`、真交叉点 `0`。

### 5.4 原生 SVG 上的官方 S-22 尺复算

用 `tests/test_p3_rail_stems.py` 的 `_axis_stem_defects` 原函数跑在原生 `export.render` SVG `<polyline c_partid="wire">`（SVG 坐标转回 `(x, -y_svg)` y-up）上，脚尖由 live `state.X/Y/Rotation/Mirror` 经 `transform_point` 与 profile 算出（与 `plan` 一致）：**7/7 脚 `s22OK=True`，`defectCount=0`**（`post_audit.json` `s22LiveSvg`）：

| specPin | 脚尖 tip | 朝外轴 axis | s22OK |
| --- | --- | --- | --- |
| `U1.1` | `(50.0, 500.0)` | `(-1.0, 0.0)` | True |
| `U1.2` | `(100.0, 470.0)` | `(0.0, -1.0)` | True |
| `U1.3` | `(150.0, 500.0)` | `(1.0, 0.0)` | True |
| `R1.1` | `(190.0, 500.0)` | `(-1.0, 0.0)` | True |
| `R1.2` | `(230.0, 500.0)` | `(1.0, 0.0)` | True |
| `R2.1` | `(250.0, 480.0)` | `(0.0, 1.0)` | True |
| `R2.2` | `(250.0, 440.0)` | `(0.0, -1.0)` | True |

### 5.5 错网负控（先红后绿，真机画布零触碰）

审计 CLI `scripts/protel2_audit.py` 严格按 `sys.exit(0 if res["ok"] else 1)` 退出（恒绿脚本在变异下会返回 exit 0，立刻被测试框架抓住）。离线对**已保存的真实文件**做 4 次独立子进程运行（①干净初跑 → ②变异期望网表 → ③变异解析后的 Protel2 副本 → ④未改真实数据恢复复跑），完整记录在 `negative_controls.json`：

| 次序 / 标签 | 变异点（仅内存/副本） | 命令模式 | exit | `ok` | 原始汇总行原文 | 关键失败明细 |
| --- | --- | --- | --- | --- | --- | --- |
| 1 `clean_initial` | 无（真实期望 + 真实 Protel2） | `--mode clean` | `0` | `true` | `clean: ok=true netsOK=4/4 pinsPartitionOK=7/7 uniqueIdDesMatch=True multiNetPins=0 unwired=0 ncOK=0/0` | `[]` |
| 2 `mutate_expect` | 期望网表副本中把 `R2.2` 从 `GND` 挪到 `MID` | `--mode tamper-expect` | `1` | `false` | `tamper-expect: ok=false netsOK=2/4 pinsPartitionOK=3/7 uniqueIdDesMatch=True multiNetPins=0 unwired=0 ncOK=0/0` | `MID` 候选网分裂为 `['$9N2','GND']`（候选并集多 `U15.2`），`GND` 候选相对新期望多 `R14.2`（即期望把 `R14.2` 从 `GND` 组拆走） |
| 3 `mutate_protel` | 解析后 Protel2 副本中把 `R14.1`（spec `R2.1`）从 `$9N2` 挪到 `GND` | `--mode tamper-protel` | `1` | `false` | `tamper-protel: ok=false netsOK=2/4 pinsPartitionOK=3/7 uniqueIdDesMatch=True multiNetPins=0 unwired=0 ncOK=0/0` | `MID` 候选网分裂为 `['$9N2','GND']`（候选并集多 `R14.2, U15.2`），`GND` 多出 `R14.1` |
| 4 `clean_restore` | 恢复未篡改真实输入复跑 | `--mode clean` | `0` | `true` | `clean: ok=true netsOK=4/4 pinsPartitionOK=7/7 uniqueIdDesMatch=True multiNetPins=0 unwired=0 ncOK=0/0` | `[]` |

`negative_controls.json` `allExpectationsMet=True`（红→红→绿序列与期望退出码完全一致）。此外合成小样自测（含空行 `Unique ID` 块格式与非本页同名 `GND` 脚干扰）也验证 clean 7/7、两组变异 3/7 红、restore 7/7 绿。

## 6. P44 四条功能关系诊断读数（诊断值，不设 30–65 机械阈）

完整官方 `_draw_p44_p1..p4` 字典、CLI stdout 行与 live 四诊断均在 `p44_report.json`：

- 官方 CLI compile 打印的 P44 行原文：
  - `P44-P1 unverified: host-pin groups — 3 part(s), 5 segment(s), flags GND=2, VCC_5V=1; counts cannot prove a functional group`
  - `P44-P2 unverified: flag clusters — flags GND=2, VCC_5V=1, 0 labelled net(s); counts cannot prove co-membership`
  - `P44-P3 unverified: 5 segment(s), path 165, direct 165, max excess 0 (VCC_5V segment 0); a necessary detour is not a gratuitous one`
  - `P44-P4 unverified: origin span [150, 40] over 3 part(s); diagnostic, not a threshold`
- **① 功能宿主脚距离（P1，诊断值，不套已退役的 30–65 阈）**：`U1.3`（VOUT）脚尖 `(150,500)`；`R1.1` 脚尖→`U1.3` 脚尖欧氏距离 **`40.0`**（`R1` origin→`U1.3` 脚尖 **`60.0`**，`R1` origin→`U1` origin **`110.0`**）；`R2.1` 脚尖→`U1.3` 脚尖欧氏距离 **`101.98`**（R2 竖放下垂所致，`R2` origin→`U1` origin **`155.242`**）；`R1.2` 脚尖→`R2.1` 脚尖欧氏 **`28.284`**（Manhattan `40.0`）。
- **② 旗域同形（P2）**：`VCC_5V` 电源旗 `count=1`，`symbolNames=["Power-5V"]`，`rotations=["0"]`，同型/同向 `True`；`GND` 地旗 `count=2`（各自服务 `U1.2` 与 `R2.2` 本地支路、不拉母线共铜），`symbolNames=["Ground-GND"]`，`rotations=["0"]`，同型/同向 `True`。电源轨用 `Power-5V` 电源字形、地用 `Ground-GND` 地字形，两套词汇不混用，0 电源网络标签。
- **③ 无绕行（P3）**：`OUT` 实画路径 **`40.0`** / 两脚 Manhattan **`40.0`**（excess `0`，0 弯）；`MID` 实画路径 **`40.0`** / 两脚 Manhattan **`40.0`**（excess `0`，1 弯由横转竖）；旗引线：R2 支路直下 `25.0`（`0` 弯，`250,440→250,415`）、U1 地支路直下 `25.0`（`0` 弯，`100,470→100,445`）、`VCC_5V` 旗引线长 `35.0`（左直出 `10` 后向上 `25` 到旗，`1` 弯）。官方 P44-P3 汇总 `path 165, direct 165, max excess 0`；`crossings=0`、SVG 非正交边 `0`、跨网铜短接 `0`、脚尖急折 `0`。
- **④ 岛两维跨度（P4）**：3 件 origin 跨度 **`x span = 150`**（`[100,210,250]`）× **`y span = 40`**（`[500,500,460]`）；宿主 part bbox 并集 `[59.5, 449.5, 254.5, 515.5]`，跨度 **`195.0 × 66.0`**（均诊断值非阈值）。

## 7. 原生渲染文件路径、SHA-256 与视觉关状态

最终原生 PNG 与 SVG 均放在本地未跟踪证据目录（**不入库**；此处仅写行内代码路径，不写 Markdown 链接）：

- 最终原生 PNG：`E:\boardwise\evidence\d2-p07-native\p07_native_final.png`
  - 字节数：`363839`；SHA-256：`a176a313f6c3745ba935df30a196a896df3e9b59039e1da313333866c4787b84`
  - 与 `draw apply --render` 生成的 `E:\boardwise\evidence\d2-p07-native\p07_apply_render.png` SHA-256 **完全一致**（`finalPngMatchesApplyRender=True`）。
- 最终原生 SVG：`E:\boardwise\evidence\d2-p07-native\p07_native_final.svg`
  - 字节数：`68098`；SHA-256：`af76581ea061245b55922d665e1cf481934f1a243d340146e672a79143b2b696`（SVG 内含图框标题栏字段文字，故仅存本地不入库）。
- 实时 Protel2 文本：`E:\boardwise\evidence\d2-p07-native\p07_protel2.net`（SHA-256 `01313c3bcdbbf9009f92b434305f396b16f2c201d78e4863636ad28ab7d8c03f`）。

实现者落图前看过离线几何预览，落图后也用 `read_image` 看过最终原生 PNG（sanity 检查，非独立签字）：页面上确为原生 A3144 符号（`VSUP/GND/VOUT` 脚名可见）+ 两只原生 0603 电阻 + 1 面 `VCC_5V` 电源旗 + 2 面地旗；左 `VSUP` 经 L 引线接 `VCC_5V` 旗、`VOUT` 向右水平铜线直连 `R13`、右端一弯向下进竖放 `R14` 再直下本地地旗，`U15` 底脚另有本地地旗，全水平字、无可见文字压线或标签悬空。

**Gate 3 正式状态：`PENDING_INDEPENDENT_CRITIC`**——视觉自审/独立视觉待主代理独立上下文凭据（§5B 实现者不给自己签字）。建议主代理/独立 critic 只拿产物路径、机器读数文件（`post_audit.json`/`lint_report.json`/`protel2_audit.json`/`p44_report.json`）与原生 PNG/SVG 复算并逐岛回答四问，按 `S-01…S-22` 与 P7 拒收清单裁决。

## 8. 给 Integrator 的 `tasks/draw-line.md` 台账更新文本（Worker 不改热文件）

> 按 AGENTS/SOP 热文件单写者纪律，`tasks/draw-line.md` 未由本 Worker 修改，请 Integrator 合入后统一原位更新「D2 光耦/P07 原生整页三关仍未做」一行：

建议替换/补记正文（光耦行与 P07 行分开写，不混三关、不混记账）：
- **D2 光耦（已完成原生整页三关，`b143ade`）**：6 件隔离光耦已落 `/test v4` 独立板 `Board5`/`Schematic6` 页 `4b4a637a79066b0d` 并过三关（证据 `docs/verification/parity-isolated-opto-1223/`）：`compile ok=True`、lint `0E/0W/0I`（`skipped=[]`）、导出 `_parse_archive` `14/14 partitionOK`、实时 Protel2 14 脚精确一致、SVG 证原副边铜域零交集、3 个 pytest 变异先红后恢复绿、独立视觉 `VERDICT: PASS`；记账为「上游显式声明后的 `automatic` 编译 + 4 处地脚受守卫修正（`agent-adjusted`）」。
- **D2 P07（原生机器两关与回读已过；视觉关以独立 critic 裁决为准，本批证据 `docs/verification/d2-p07-native/`）**：P07 以真实 A3144 霍尔传感器（LCSC `C18221460`）`VOUT` 输出经 `1k` `R1` 串联、下垂 `1k` `R2` 到本地地旗（`MID` 严格 2 脚）的物理电路表达，在 `/test v4` 新建专用页（`Schematic2` 内页 `P18`，`pageUuid=2e2aa107ff1f4ba7`，`schematicUuid=e5fda5bc45dc38c8`）经受守卫 `preflight → compile → plan → apply`（无 `--force`）落图保存；记账为 **`automatic`（上游显式 `mainPaths`/`userLocks`/`flagShareGroups`/`partTexts` 等 PresentationSpec 声明后编译，非裸 propose 零声明，落图后零画布手调）**。机器侧：`preflight ok=True`（真实 `1170×825` 图幅）、`compile ok=True`（`min_text_gap=5`、0 标签、0 交叉）、`plan ok=True`、`apply ok=True` 且 `verification.ok=True`、`save.ok=True`（宿主 `savedVerified=false`，持久性 `saved_unverified`）；本页过滤网表 `draw lint` `0E/0W/1I`（`INFO` 为 `L9-board-fill` 2.4% 填充率提示，`skipped=[]`，L12 已运行；未过滤整份 55 件网表另报其他页 `JCAM501` 跨页 ERROR 已单独披露）；Protel2 按本页 Unique ID 过滤 `7/7` 脚、`4/4` 网精确一致，`MID` 仅 2 脚，双错网负控先红后绿；原生 SVG 官方 S-22 尺 `7/7`、跨网铜短接 `0`；未写任何既有页（全工程仅新增该页 UUID，11 个禁写页结构指纹未变）。Gate 3 视觉关由主代理另派独立上下文 critic 裁决，裁决前不写「P07 三关全过」。

## 9. 复现命令与未做/风险项

- 复现顺序（在任务 worktree 根目录，`PYTHONPATH=src`，`BOARDWISE_NO_AUTO_DAEMON=1`）：
  1. `python docs/verification/d2-p07-native/scripts/prepare_inputs.py`（重建 inputs 并跑 profile 断言）；
  2. 真机链只在 `lock-run --name bridge-real` 内跑 `python docs/verification/d2-p07-native/scripts/native_pipeline.py`（注意：对已含 `page_identity.json` 且已落图的 worktree 重跑会在「新页必须 0 件」守卫处拒绝，防重复落图——这是设计行为；离线汇总可用 `... --assemble-local-only`）；
  3. 离线后处理：`python docs/verification/d2-p07-native/scripts/native_pipeline.py --assemble-local-only` 与 `python docs/verification/d2-p07-native/scripts/postprocess_audit.py`（跑 4 次 Protel2 审计、两份 lint、SVG S-22/铜域、P44 并写汇总 JSON）。
- 未改 `src/`、`tests/`、`tools/`、`contracts/` 或任何共享热文件；未跑 L2/L3 pytest（无生产源码改动，按测试成本纪律不自发全量）；一次性探针与后处理均单进程、带超时。
- 范围与重试披露：真机 `sch.doc.new` 只成功调用 1 次（首次进锁在 `before_census` 因 `sys.get_document_source` 宿主 API 实测 0 参拒绝，发生在建页之前、工程零写入；修复后第二次进锁完成全部落图与回读，随后仅本地离线处理，未再进锁、未重放 apply、未删页）。无超出白名单文件改动。
- 残余风险：`HALL` 仅 rot0 校准已遵守；`save.answered.savedVerified=false`（持久性 `saved_unverified`）；`draw lint` 的 1 条 `L9-board-fill` INFO 和未过滤网表跨页 `JCAM501` 行为属生产规则对整页/整原理图的既有口径，已如实分列未掩藏；Gate 3 视觉结论待独立 critic。
