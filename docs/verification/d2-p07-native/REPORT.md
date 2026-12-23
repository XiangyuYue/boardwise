# D2 P07 第 3 轮原生落图与机器两关实测报告（d2-p07-r3）

> 状态：**机器两关（编译/自审闸与逐脚连通回验）通过；Gate 3 视觉关待全新盲测独立 critic 与主代理亲看裁决**。本 builder 按 `boardwise-draw` §5B 不代签视觉关。

## 0. 批次身份、基线与页纪律

- 任务 / worktree / 分支：`d2-p07-r3` / `E:\boardwise\.tmp_wt\d2-p07-r3` / `task/d2-p07-r3`；基线 `base_sha = 55df44a189a403c7442ba8aed5e9e54d8fee68ad`（即引擎修复合入后的本地 `main`，已含 `_lead_starts_along_escape` 与 `tests/test_p3_rail_stems.py` 5 个回归测试）。
- 唯一落图页：`ALLOWED_TEST_PAGE = 2e2aa107ff1f4ba7`（`Schematic2`，`schematicUuid = e5fda5bc45dc38c8`，页标签 `P18`）；目标工程 `/test v4`，`projectUuid = 1ea6af15c2b1bd8132b46a0648d4e149ced21066c4a6650bbffd40dc5e286a5b`。
- 页纪律实测：零新建页/板（未调用 `sch.doc.new`，全工程模型页 UUID 数前后均为 12，`added=[] / removed=[]`，`doc.list` `schematicPages` 前后均为 `12`）；本批**零 `draw discard`**（落图前锁内现测 census 为 `0/0/0`）；`draw apply` 未带 `--force`；落图后**零画布手调**（`attributeMoveCount=0`，未调用任何 ATTR 位姿/可见性微调）；`--page` 与 `plan.target.pageUuid` 均为 `2e2aa107ff1f4ba7`，11 个既有页 UUID 硬编码于脚本 `FORBIDDEN_PAGE_UUIDS` 并断言 `ALLOWED_TEST_PAGE not in FORBIDDEN_PAGE_UUIDS`。
- 真机串行纪律：全部 bridge 读写均在 `E:\boardwise\.venv\Scripts\python.exe tools\swarm_task.py lock-run --repo E:\boardwise --name bridge-real -- ...` 锁内执行；全程连接主代理已在 61190 端口运行的 daemon（`BOARDWISE_NO_AUTO_DAEMON=1`），未 kill/restart daemon，未运行 `bridge start`。
- 光耦部分不在本批范围：6 件隔离光耦三关已在 commit `b143ade` 完成（证据目录 `docs/verification/parity-isolated-opto-1223/`），本批未重画光耦。

## 1. 前因后果链：Round 1 → Round 2 → 引擎修复 → Round 3

1. **Round 1（commit `bc08556`，已归档于 `round1/`）**：在 `/test v4` 新建本任务专用页 `2e2aa107ff1f4ba7`（标签 `P18`），经生产 `preflight → compile → plan → apply` 落图：机器两关过（Protel2 `7/7`、导出模型 `7/7`、错网负控过、lint `0E/0W/1I skipped=[]`），但独立 critic 视觉判 `VERDICT: FAIL`，唯一原因是 worker 在 `presentation.json` 多写 `partTexts` 覆盖导致电阻位号/值字位置偏离 S-20（见 `round1/VISUAL_CRITIC_VERDICT.md`、`round1/REPORT_R1.md`）。随后 Round 2 用生产 `draw discard` 在 `bridge-real` 锁内干净撤回 R1 图元，页 census 回到 `0 件/0 线/0 旗`（`r2_discard_and_census.json`、`r2_preflight.json` `ok=True`）。
2. **Round 2（未落画布，已归档于 `round2/` 与根 `r2_*`）**：去掉 `partTexts` 后离线 S-20 达标（`min_text_gap=7.43835`），但撞上 `drawcompiler.py` 中 `_rail_flag_seat` 对水平 GND 引脚直接竖直挂旗杆、导致脚尖立刻垂直急折的 S-22 引擎缺口（典型拒因原文：`axis: R2.2 net=GND tip=(290.0, 500.0) outward=(1.0, 0.0); turned at the toe to (0.0, -25.0)`），S-20 与 S-22 无法同时通过。按纪律 Round 2 未落画布，页保持空页。原根 `REPORT.md`（R2 版）已原样复制归档为 `round2/REPORT_R2.md`（SHA-256 `5c16ccccb3af87e7e6b6aaa4f10e365113a1508447617cc3791545cbf7cc734c` 与原件一致，见 `round2/SHA256SUMS.json`，共登记 `21` 项含根目录各 `r2_*` 文件哈希），R2 `presentation` 副本存于 `round2/inputs_presentation.json`（SHA-256 `fe7056f9c3b30e27afc48f800eb2101f95eec91d83ad18da05dcc29dab974d55`）。`round1/`、根目录各 `r2_*`、`scripts/protel2_audit.py` 以及 R1 根目录其余跟踪文件均原样未改（git status 无改动）。
3. **引擎根因与最小修复（已合入本地 `main`）**：`_rail_flag_seat` 在给水平朝向电源/GND 脚放旗时未保证首段先沿引脚朝外轴直出，直接把旗杆竖接在脚尖上造成 S-22 脚尖急折。修复在 `drawcompiler.py` 新增 `_lead_starts_along_escape` 守卫并最小修正 `_rail_flag_seat` 分支，配套 `tests/test_p3_rail_stems.py` 5 个回归测试；merge commit `55df44a189a403c7442ba8aed5e9e54d8fee68ad`，L2 `release-374a5ed28e` **passed**。
4. **Round 3（本轮）**：在上述已修复基线 `55df44a` 上，使用 Lead 离线验证过的三输入文件，在同一既有空页 `2e2aa107ff1f4ba7`（`P18`）重走完整生产链并实测机器两关与原生渲染。

## 2. 输入与基线核验（Step 0 / Step 1）

- 三输入文件复制自 Lead 本地目录 `E:\boardwise\.tmp_dispatch_1223\p07_r3_offline\`（`circuit.json` / `presentation.json` / `profiles.json`）到 worktree `docs/verification/d2-p07-native/inputs/`。核验结果（完整记录 `r3_input_hashes.json`）：
  - `partTexts` 不存在（`False`），`textPlacement` 为 `native-attr`；
  - `userLocks` 精确为 `U1(100,500,rot0)`、`R1(210,500,rot0)`、`R2(270,500,rot0)`；
  - `circuit.json` 与 `profiles.json` 的 SHA-256 与 R1 `round1/inputs/` 逐字节一致（物理拓扑与已校准符号 profile 未变）。

| 文件 | SHA-256 | 与历史版本关系 |
| --- | --- | --- |
| `inputs/circuit.json` | `c90a1478b49859404aea72c85111be3255673c91ad8a3e1de5df623dc08b8567` | 与 R1 完全一致 |
| `inputs/presentation.json`（R3） | `5ef4c4dc058dcbee9be0ac0ced4793377a743e6e05fbf772a90b1260ba423db9` | R1 为 `6a62b07682d0…`、R2 为 `fe7056f9c3b3…`；R3 去掉 `partTexts` 并采用修复后 Lead 验证配方 |
| `inputs/profiles.json` | `179ce9f138955f4bf4744feaaef6301ab74171dd6d4f746ce229bcbd00240e8b` | 与 R1 完全一致（真机已校准 profile） |

- 物理拓扑（源 `CircuitSpec` 网表）：`VCC_5V`（`power`，成员 `U1.1`）、`GND`（`gnd`，成员 `U1.2`/`R2.2`）、`OUT`（`signal`，成员 `U1.3`/`R1.1`）、`MID`（`signal`，成员 `R1.2`/`R2.1`，严格 2 脚）。电源与地一律走旗标，信号网走实线铜连接（0 网络标签）。

## 3. Step 2 活页 preflight 与离线闸

- 活页身份：`doc.open {"uuid":"2e2aa107ff1f4ba7"}` 后轮询 `sys.identity` 确认 `activeDocument.uuid == 2e2aa107ff1f4ba7`、`consistent == True`、焦点工程名 `/test v4`、`projectUuid` 匹配并等 1.2s 再确认。
- 落图前 census（现读 `sch.geometry`）：Step 2 preflight 前 `{'parts': 0, 'wires': 0, 'flags': 0}`；Step 3 `plan` 前锁内再次现测 `{'parts': 0, 'wires': 0, 'flags': 0}`（两次均 `0/0/0`）。未触发任何 `discard`。
- `boardwise draw preflight --project "test v4" --page 2e2aa107ff1f4ba7 --json docs/verification/d2-p07-native/r3_preflight.json`（未带 `--page-box`）：`exit=0`，`ok=True`，`pageUuid=2e2aa107ff1f4ba7`，真实 `pageBox = [0.0, 0.0, 1170.0, 825.0]`，`keepouts = [[460.0, 10.0, 1160.0, 190.0]]`（右下标题栏禁地，本图所有器件/线/旗均位于左侧 y≈445–550 区域，远离禁地）。
- worktree 编译器代码核验：`src/boardwise/engines/drawcompiler.py` 含 `_lead_starts_along_escape`（第 29099 行定义、第 29246 行调用），离线 `compile` 与 `plan` 子进程均设 `PYTHONPATH` 指向本 worktree `src`，运行本 worktree 修复后代码。
- `draw compile`：`exit=0`，`ok=True`，候选数 `1`（索引 `0`，文件 `cand1.layout.json`/`cand1.svg` 为 1-based 文件名；`plan` 传 `--candidate 0` 与离线选中候选一致）。
- 离线机器与样式闸汇总（`r3_offline_gate.json` `overallOfflineOK = True`）：
  - `readability.check`：`hard_violations = []`（0）、`grammar_findings = []`（0）；
  - 官方 S-22 尺（`test_first_draft_spec_enrichment._axis_expectations` + `test_p3_rail_stems._axis_stem_defects`）：`s22Defects = []`（0 缺陷）；
  - `min_text_gap = 7.438345900814855`（> 0；SVG 底部 soft metrics 文本读数 `7.43835` 交叉一致）；
  - `labels` 数量 = `0`（0 网络标签）；
  - 派生网表 `partitionOK = True`，`wiredPinCount = 7`，`MID` 网成员严格 `['R1.2', 'R2.1']`（`midPrivateOK = True`）；
  - 其它软读数：`crossings = 0.0`、`bends = 2.0`、`wire_length = 175`。

### 3.1 离线 S-20 位号/值坐标与 SVG `<text>` 交叉核对（`r3_offline_gate.json` `candidates[0].s20`）

坐标系约定：`layout.json` 中 bbox 为原理图 Y-up 的 `[left, bottom, right, top]`（y 越大越靠上）；离线 SVG `<text>` 元素的坐标满足 `y_svg = 828.0 - y_anchor_up` 且 `x` 与 layout 锚点 x 在 0.01 内一致（每件 ref/val 按文本+x 独立匹配校验，`svgMatchToLayoutAnchorOK` 全 True，避免两个同为 `1k` 的值串混淆）。

| 器件（离线 specId） | 本体 bbox（Y-up） | ref 文本 / bbox / 锚点 | 值文本 / bbox / 锚点 | ref 在本体上方 | 值在本体下方 | 靠左（dx 距本体左边） | 旋转 | 重叠 | SVG `<text>` 复核 |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| `U1` | `[59.5, 479.5, 140.5, 515.5]` | `U1` / `[58.3, 519.5, 67.436, 529.5]` / `[62.868, 524.5]` | `A3144` / `[58.3, 459.5, 78.966, 469.5]` / `[68.633, 464.5]` | `True`（余量 `4.0`） | `True`（余量 `-10.0`） | ref `-1.2` / val `-1.2`（靠左非右列） | ref `0.0` / val `0.0` | 无 | `True` |
| `R1` | `[199.5, 495.5, 220.5, 504.5]` | `R1` / `[200.0, 505.0, 209.136, 515.0]` / `[204.568, 510.0]` | `1k` / `[200.0, 485.0, 207.549, 495.0]` / `[203.774, 490.0]` | `True`（余量 `0.5`） | `True`（余量 `-0.5`） | ref `0.5` / val `0.5`（靠左非右列） | ref `0.0` / val `0.0` | 无 | `True` |
| `R2` | `[259.5, 495.5, 280.5, 504.5]` | `R2` / `[260.0, 505.0, 269.136, 515.0]` / `[264.568, 510.0]` | `1k` / `[260.0, 485.0, 267.549, 495.0]` / `[263.774, 490.0]` | `True`（余量 `0.5`） | `True`（余量 `-0.5`） | ref `0.5` / val `0.5`（靠左非右列） | ref `0.0` / val `0.0` | 无 | `True` |

离线选中候选布局 JSON 已存 `docs/verification/d2-p07-native/r3_layout.json`（SHA-256 `78e3fd36bd2c5fca54524c22686f6d73cd1896da3b2dd01c275376550143a4d3`）；离线候选 SVG 存本地 `E:\boardwise\evidence\d2-p07-native\r3_offline_cand.svg`（`11500` bytes，SHA-256 `33f60e6616557e1da61d2e4a9d29017babf319257e971cf646569cb088f1fbb0`）。`textBodyOverlaps` 与 `textTextOverlaps` 均为空数组。

## 4. Step 3 生产 plan → apply（无 `--force`）→ save（`bridge-real` 锁内）

- `draw plan`（`r3_plan_summary.json`、`r3_plan.json`）：`exitCode=0`，`ok=True`，`planTargetPageUuid=2e2aa107ff1f4ba7`（不在 11 禁写页集合内）；`partCount=3`，`wireCount=5`，`flagCount=3`，`attributeMoveCount=0`。
- `draw apply`（`r3_apply_summary.json`，完整原始报告在本地 `E:\boardwise\evidence\d2-p07-native\r3_apply_raw.json`）：命令 argv 完整记录于 `r3_apply_summary.json`，核心为 `boardwise draw apply docs/verification/d2-p07-native/r3_plan.json --page 2e2aa107ff1f4ba7 --circuit .../inputs/circuit.json --presentation .../inputs/presentation.json --profiles .../inputs/profiles.json --project "test v4" --render <本地 p07_r3_apply_render.png> --json <本地 r3_apply_raw.json>`（**无 `--force`**）。
  - 读数：`processExitCode=0`，`exitCode=0`，`ok=True`，`outcome="applied"`，`verification.ok=True`，`save.ok=True`；
  - `save.answered`：`{"saved": true, "savedVerified": false, "hostAnswer": true, "stateReadback": "unavailable"}` → 持久性如实记为 **`saved_unverified`**（宿主回报 `saved=true` 但 `savedVerified=false`、`stateReadback=unavailable`，与 R1 宿主口径一致；保存后已重新 `doc.open` + `sys.identity` 确认焦点在本页并回读到 3 件器件）；
  - 新增审查发现 `newBySeverity`：`{"ERROR": [], "WARN": [], "INFO": []}`；`forcedWarns=[]`；控制台含 `values 3/3 written · read back and equal` 与 `verify  live ok · canvas ok`；
  - 审计透明说明：第一次锁内脚本在 `draw apply` 成功并写完 `r3_plan_summary.json`/`r3_apply_summary.json`/`r3_mapping.json` 后，于本地保存 Protel2 哈希时因脚本内函数别名笔误（调用了未定义的 `sha(...)`，common 中定义名为 `sha_bytes(...)`）中断在只读回读阶段。随后**未重跑 `plan` 或 `apply`**，只在 `bridge-real` 锁内运行只读回读与渲染续抓脚本，重新从 `sch.geometry` 现读重建 `r3_mapping.json`，并断言两次映射的 `UniqueId` 完全一致（通过）。整个过程画布位姿/文字/旗位零手改。

### 4.1 页 census before / after 与保存后宿主位号 / UniqueId 映射（`r3_mapping.json`）

- Live `sch.geometry` census：落图前 `0 件 / 0 线 / 0 旗` → 落图保存后 **`3 件 / 5 线 / 3 旗`**（`netlabels` 数 = `0`）。

| specId | 计划位号 | 宿主保存后位号 | UniqueId | primitiveId / record_id | live (X, Y) | rotation / mirror | 位置匹配距离 | 符号（native） |
| --- | --- | --- | --- | --- | --- | --- | --- | --- |
| `U1` | `U15` | `U15` | `gge55` | `98197480e877710b` | `(100, 500)` | `0` / `False`（与计划一致 `True`） | `0.0` | `A3144` |
| `R1` | `R13` | `R13` | `gge53` | `5d68e668bce41910` | `(210, 500)` | `0` / `False`（与计划一致 `True`） | `0.0` | `0603WAF1001T5E` |
| `R2` | `R14` | `R14` | `gge54` | `3e9e463d1b2d971c` | `(270, 500)` | `0` / `False`（与计划一致 `True`） | `0.0` | `0603WAF1001T5E` |

Native 旗标实测（`r3_live_readback_summary.json` `netflagsLive`）：`VCC_5V` 旗 `(40, 525)` rot `0`（`Power-5V`），`GND` 旗 `(100, 445)` rot `0` 与 `(320, 475)` rot `0`（`Ground-GND`）；均来自宿主真实库 native symbol，器件符号 `A3144`（SOT-23）与 `0603WAF1001T5E` 为宿主已校准 native profile 落图。

## 5. 保存后逐脚连通回验（机器第 2 关）

### 5.1 Protel2 按本页 Unique ID 过滤逐脚核对（未改动的 `scripts/protel2_audit.py`）

- 实时 `sch.netlist` Protel2 保存于本地 `E:\boardwise\evidence\d2-p07-native\r3_protel2.net`（SHA-256 `af46fd0d76d1b7a628ee786d722da9aa893e8985240fc96c5ea9b975f2e8fba0`；`protelTotalComponentBlocks=55` 为整工程器件块数，`pageComponentCountExpected=3`）。按本页 3 件 `UniqueId`（`gge53/gge54/gge55`）映射到宿主最新位号过滤后核对：
  - 总体：`ok=True`，`pinPartitionAllOK=True`，`pinCountExpected=7`（逐脚 `partitionOK=True` **7/7**），`netCountOK/netCountExpected = 4/4`，`uniqueIdDesMatch=True`（Protel2 组件段 `Unique ID` 与 live 位号逐一对应），`distinctLiveGroups=4` / `distinctExpectedGroups=4`（4 个独立网络无合并短接），`multiNetPins=0`、`unwiredExpectedPins=0`、`ncTotal=0`。

| 源网 | 类 | Protel2 宿主网名 | 本页期望成员（live 位号） | 本页实测成员 | 缺失 / 多出 | 网名精确相等 | 跨页同网脚处理 |
| --- | --- | --- | --- | --- | --- | --- | --- |
| `OUT` | `signal` | `$9N8` | `["R13.1", "U15.3"]` | `["R13.1", "U15.3"]` | `0 / 0` | `None` | 非本页同网脚 0 个按 Unique ID/页归属排除 |
| `MID` | `signal` | `$9N7` | `["R13.2", "R14.1"]` | `["R13.2", "R14.1"]` | `0 / 0` | `None` | 非本页同网脚 0 个按 Unique ID/页归属排除 |
| `VCC_5V` | `power` | `VCC_5V` | `["U15.1"]` | `["U15.1"]` | `0 / 0` | `True` | 非本页同网脚 0 个按 Unique ID/页归属排除 |
| `GND` | `gnd` | `GND` | `["R14.2", "U15.2"]` | `["R14.2", "U15.2"]` | `0 / 0` | `True` | 非本页同网脚 15 个按 Unique ID/页归属排除 |

说明：`OUT`/`MID` 在图面上为连续实线铜连接、无网络标签，宿主在 Protel2 导出中给这两条铜线分配自动网名 `$9N8` / `$9N7`（`namedNetExactMatch=null` 表示不按网名比较而按连通分区与成员核对）；`VCC_5V`/`GND` 经旗标得名，网名精确相等（`true`）。`MID` 严格为 `{R13.2, R14.1}` 两脚，无第三脚。

逐脚 7 行明细（全部 `partitionOK=True`）：

| specPin | livePin | 源网 | Protel2 网名 | 期望 live 组 | partitionOK |
| --- | --- | --- | --- | --- | --- |
| `R1.1` | `R13.1` | `OUT` | `$9N8` | `["R13.1", "U15.3"]` | `True` |
| `U1.3` | `U15.3` | `OUT` | `$9N8` | `["R13.1", "U15.3"]` | `True` |
| `R1.2` | `R13.2` | `MID` | `$9N7` | `["R13.2", "R14.1"]` | `True` |
| `R2.1` | `R14.1` | `MID` | `$9N7` | `["R13.2", "R14.1"]` | `True` |
| `U1.1` | `U15.1` | `VCC_5V` | `VCC_5V` | `["U15.1"]` | `True` |
| `R2.2` | `R14.2` | `GND` | `GND` | `["R14.2", "U15.2"]` | `True` |
| `U1.2` | `U15.2` | `GND` | `GND` | `["R14.2", "U15.2"]` | `True` |

### 5.2 错网负控 4 次原始记录（`r3_negative_controls.json`）

未改动的生产对账脚本 `scripts/protel2_audit.py` 通过子进程独立运行 4 次（`clean` → `tamper-expect` → `tamper-protel` → `clean`），`allExpectationsMet = True`，`inputFilesUnchanged = True`（审计前后 `circuit.json`、`r3_protel2.net`、`r3_mapping.json` 的 SHA-256 不变，变异只发生在脚本内存副本）：

1. `clean_initial`（`--mode clean`）：`exitCode = 0`, `ok = true`
   - 命令：`python -B --mode clean --protel2 E:\boardwise\evidence\d2-p07-native\r3_protel2.net --circuit E:\boardwise\.tmp_wt\d2-p07-r3\docs\verification\d2-p07-native\inputs\circuit.json --mapping E:\boardwise\.tmp_wt\d2-p07-r3\docs\verification\d2-p07-native\r3_mapping.json --out E:\boardwise\evidence\d2-p07-native\r3_pa_clean_initial.json`（解释器 `E:/boardwise/.venv/Scripts/python.exe`）
   - stdout 原文：`clean: ok=true netsOK=4/4 pinsPartitionOK=7/7 uniqueIdDesMatch=True multiNetPins=0 unwired=0 ncOK=0/0`
2. `mutate_expect`（`--mode tamper-expect`）：`exitCode = 1`, `ok = false`
   - 命令：`python -B --mode tamper-expect --protel2 E:\boardwise\evidence\d2-p07-native\r3_protel2.net --circuit E:\boardwise\.tmp_wt\d2-p07-r3\docs\verification\d2-p07-native\inputs\circuit.json --mapping E:\boardwise\.tmp_wt\d2-p07-r3\docs\verification\d2-p07-native\r3_mapping.json --out E:\boardwise\evidence\d2-p07-native\r3_pa_tamper_expect.json`（解释器 `E:/boardwise/.venv/Scripts/python.exe`）
   - stdout 原文：`tamper-expect: ok=false netsOK=2/4 pinsPartitionOK=3/7 uniqueIdDesMatch=True multiNetPins=0 unwired=0 ncOK=0/0`
3. `mutate_protel`（`--mode tamper-protel`）：`exitCode = 1`, `ok = false`
   - 命令：`python -B --mode tamper-protel --protel2 E:\boardwise\evidence\d2-p07-native\r3_protel2.net --circuit E:\boardwise\.tmp_wt\d2-p07-r3\docs\verification\d2-p07-native\inputs\circuit.json --mapping E:\boardwise\.tmp_wt\d2-p07-r3\docs\verification\d2-p07-native\r3_mapping.json --out E:\boardwise\evidence\d2-p07-native\r3_pa_tamper_protel.json`（解释器 `E:/boardwise/.venv/Scripts/python.exe`）
   - stdout 原文：`tamper-protel: ok=false netsOK=2/4 pinsPartitionOK=3/7 uniqueIdDesMatch=True multiNetPins=0 unwired=0 ncOK=0/0`
4. `clean_restore`（`--mode clean`）：`exitCode = 0`, `ok = true`
   - 命令：`python -B --mode clean --protel2 E:\boardwise\evidence\d2-p07-native\r3_protel2.net --circuit E:\boardwise\.tmp_wt\d2-p07-r3\docs\verification\d2-p07-native\inputs\circuit.json --mapping E:\boardwise\.tmp_wt\d2-p07-r3\docs\verification\d2-p07-native\r3_mapping.json --out E:\boardwise\.tmp_wt\d2-p07-r3\docs\verification\d2-p07-native\r3_protel2_audit.json`（解释器 `E:/boardwise/.venv/Scripts/python.exe`）
   - stdout 原文：`clean: ok=true netsOK=4/4 pinsPartitionOK=7/7 uniqueIdDesMatch=True multiNetPins=0 unwired=0 ncOK=0/0`

输出文件：clean 恢复结果存跟踪文件 `r3_protel2_audit.json`（**未覆盖** R1 根目录既有 `protel2_audit.json`），其余 3 次原始输出 JSON 存本地 `E:\boardwise\evidence\d2-p07-native\` 下 `r3_pa_clean_initial.json`、`r3_pa_tamper_expect.json`、`r3_pa_tamper_protel.json`。两次变异均把通过数打到 `netsOK=2/4`、`pinsPartitionOK=3/7`（`rc=1` 先红），恢复 `clean` 后立即回到 `4/4`、`7/7`（`rc=0` 复绿），证明对账脚本非恒绿。

### 5.3 导出模型 `_parse_archive` 复核与原生 SVG 连通/S-22 复核

- 本地导出工程文件（`sys.get_project_file`，均不 commit）：落图前 `E:\boardwise\evidence\d2-p07-native\r3_export_before_plan.epro2`（SHA-256 `6aab574882004dcba5aaeaee72cced5462ba027afe5af38d6be00e2e0dc45ccd`；Step 2 preflight 前另一份 `r3_export_before_apply.epro2` SHA-256 `535dbc7e48bf19fa7cca7a66b65ea360f655f1d0898ff21adf34736466813631`），落图保存后 `E:\boardwise\evidence\d2-p07-native\r3_live_export_after.epro2`（SHA-256 `7e7d7a430c70fec7716e628cbbe4e9527b47cf2642c0804537ad0267db9bfb6b`）。
- `_parse_archive` 模型复核（`r3_post_audit.json` `gate2Connectivity.modelAudit`）：按本页 placement 与 `component.props['unique_id']`（注意 `c.uid` 是库符号 UUID 而非实例 `UniqueId`）匹配本页 3 件，`modelInstanceUniqueIdMatchesLiveAll=True`，`modelRecordIdMatchesLivePrimitiveIdAll=True`（模型 `symbol_placements.record_id` 与 live `primitiveId` 逐件一致），`pin_net_keys_match_expected=True`，逐脚分区 **7/7**（`pinPartitionAllOK=True`）。模型网名：`OUT`→`NET1`（成员 `U15.3,R13.1`）、`MID`→`NET2`（成员 `R13.2,R14.1`）、`VCC_5V`→`VCC_5V`、`GND`→`GND`；本页 `flagFacts` 3 条。
- 原生 `export.render` SVG 铜连通并查集与官方 S-22 尺（`r3_post_audit.json`）：解析 `c_partid="wire"` 的 `<polyline>` 共 `7` 条折线（转 `(x, -y_svg)` 回 Y-up），`crossNetCopperShortCount = 0`（0 跨网短接），`signalSingleCopper` 中 `OUT`/`MID` 均为 `True`（各自单一铜连通域），非正交线段 `0`、交叉点 `0`；原生 S-22 `passCount/pinCount = 7/7`、`defectCount = 0`（`allOK = True`）。

## 6. 11 个既有页零写入与零新增页证据（`r3_census_audit.json`）

- 写入目标白名单约束：`plan.target.pageUuid` 为 `2e2aa107ff1f4ba7`，`draw apply --page` 为 `2e2aa107ff1f4ba7`，所有 `doc.open` / `sch.geometry` / `export.render` 目标均为本任务页；11 个禁写页 UUID 从不作为任何命令目标。
- 导出模型前后逐页结构指纹对比（`page_model_fingerprints` 对 designator、`record_id`、`part_id`、value/lcsc/mpn、pin 编号、rotation、mirror、unit_count、逐页 pin-net **连接分区**、所有命名网分配、`flag_facts` 证据做 canonical JSON 的 SHA-256）：
  - `allForbiddenStructuralFingerprintsUnchanged = True`（**11/11 不变**）；
  - `allForbiddenComponentCountsUnchanged = True`、`allForbiddenFlagCountsUnchanged = True`、`allForbiddenNamedNetAssignmentsUnchanged = True`（命名网分配 diff 全为 0）；
  - 全工程模型页 UUID 集合：`added=[]`、`removed=[]`，页数 `12 -> 12`；`doc.list` `schematicPages` 前后均为 `12`（不变），`pageUuids` 集合不变（`True`）；
  - 本任务页 `2e2aa107ff1f4ba7` 前后均在模型页集合中（`allowedTestPagePresentBeforeAndAfter = True`），模型内器件数 `0 -> 3`（唯一发生变化的页）。
  - **自动编号位移如实披露**：本页 `OUT`/`MID` 为无网络标签实线铜网，导出模型按未命名铜网编号规则占用了 `NET1`/`NET2` 等序号，导致 11 个既有页上共 `74` 个引脚的**原始未命名网标签字符串 `NET<n>` 编号平移**（`totalRawAutoNetNumberLabelShiftedPinCount=74`）。这只是自动编号标签改名位移：**逐脚连接分区（哪些脚连在同一个铜网上）、所有命名网分配、`record_id`/位姿/值均逐字节未变**（由不含自动编号字面名、只含等价连接分区的 `structuralFingerprintSha256` 11/11 完全一致所证明）。此现象与 R1 相同，属导出模型对全工程无名铜网顺序编号的固有行为。

## 7. Step 4 原生最终渲染、`draw lint` 与 P44 诊断

### 7.1 原生 PNG / SVG 精确路径与 SHA-256（供盲测 critic 直接使用）

渲染前已重新 `doc.open` 本任务页、轮询 `sys.identity` 确认 `activeDocument.uuid == 2e2aa107ff1f4ba7` 且 `consistent == True`、等待 1.2s 后再确认，随后调用生产 `export.render`（`format` 为 `png`/`svg`、`scope` 为 `page`、`pageUuid` 为 `2e2aa107ff1f4ba7`）：

| 产物 | 绝对路径（行内代码） | 字节数 | SHA-256 | 校验 |
| --- | --- | --- | --- | --- |
| 原生最终 PNG | `E:\boardwise\evidence\d2-p07-native\p07_r3_native_final.png` | `363394` | `0ff183ec397d54832f393e335d16dc7510fcc6afa78065257a53ae30abb38777` | PNG magic `True`，非空；与 `draw apply --render` 图逐字节一致（`True`） |
| 原生最终 SVG | `E:\boardwise\evidence\d2-p07-native\p07_r3_native_final.svg` | `68066` | `657c98a612c8d0cdcda4469bca2defc874054d56eb415943dc5a6d1dc7ca4533` | 非空有效 SVG（S-22/lint 已解析通过） |
| apply 阶段渲染 PNG | `E:\boardwise\evidence\d2-p07-native\p07_r3_apply_render.png` | — | `0ff183ec397d54832f393e335d16dc7510fcc6afa78065257a53ae30abb38777` | 与最终 PNG SHA-256 相同 |

跟踪信息文件：`docs/verification/d2-p07-native/r3_render_info.json`。以上 `.png`/`.svg`/`.epro2` 均只存本地，**不入 git**。

### 7.2 `draw lint`（`r3_lint_report.json` / `r3_lint_report_unscoped_fullschematic.json`）

- 命令（离线 replay，给齐 4 个生产输入使各 lint 层无无谓 skip）：`boardwise draw lint --snapshot <本地 r3_lint_snapshot.json> --render <本地 p07_r3_native_final.svg> --bodies <本地 r3_lint_bodies.json> --netlist <网表 JSON> --json <报告 JSON>`。其中 `r3_lint_bodies.json` 来自 live `sch.geometry` 实测 part bboxes（3/3 measured），快照来自保存后 live `sch.geometry`。
- **本页 Unique ID 过滤网表**（`r3_lint_netlist_page_scoped.json`）：EasyEDA `sch.netlist` 的 `components` 字典键即组件 `Unique ID`，只保留本页 3 个 `UniqueId`（`gge53, gge54, gge55`）对应条目深拷贝，**不改任何 `pinInfoMap.net`**，断言 3 个 `UniqueId` 全部存在于宿主网表中。
  - 读数：**`ERROR = 0 / WARN = 0 / INFO = 1`**，`skipped = []`（`skippedCount = 0`），`exitCode = 0`、`reportExitCode = 0`（`netlistStats` 见 `r3_post_audit.json` `lintPageScoped.netlistStats`，L12 网表谓词实际运行）。
  - 唯一 1 条 `INFO`：`L9-board-fill` — `placed content spans 280×80 of the 1170×825 sheet (2.3%) — the layout distribution is worth an eye before the page is called done`（填充率提示，非 ERROR/WARN）。
- **未过滤整份宿主 EasyEDA 网表对照**（`r3_lint_report_unscoped_fullschematic.json`）：
  - 读数：**`ERROR = 1 / WARN = 0 / INFO = 1`**，`skipped = []`（`skippedCount = 0`），`exitCode` 非零（因 1 条 ERROR，如实记录于报告 JSON）。
  - 差异来源解释：未过滤网表包含 `Schematic2` 其它既有页的器件，L12 对网表内全部组件做检查，命中既有页 `ebcec80076a7659e`（属于 11 个禁写既有页之一）上的连接器 `JCAM501`（`unique_id=gge7`，非本任务页器件）：`netlist: JCAM501 puts pins 13 and 21 both on net GND — its pins are all the passive numeric shape, so two ends on one net is still a part shorted to itself`。该 ERROR 与 R1 未过滤网表报告的 `JCAM501` ERROR 完全相同，属其它既有页既有状态；本页 3 件器件无 ERROR。

### 7.3 P44 四条功能关系诊断数（`r3_p44_report.json`，非机械阈）

非机械阈说明：P44 四条均为功能关系诊断读数，**不设 30–65 等机械阈值裁决**（`docs/draw.md` §Baseline 与 `boardwise-draw` §5B/§5C 明确机器读数不能替代逐岛视觉，P1–P4 官方状态均为 `unverified` 而非 pass/fail 阈值判定）。

官方 `draw compile` stdout P44 相关行原文：

```text
  delivery: UNVERIFIED — route automatic, visual review required (single-module candidate 0; compile ok is not an acceptance)
  P44-P1 unverified: host-pin groups — 3 part(s), 5 segment(s), flags GND=2, VCC_5V=1; counts cannot prove a functional group
  P44-P2 unverified: flag clusters — flags GND=2, VCC_5V=1, 0 labelled net(s); counts cannot prove co-membership
  P44-P3 unverified: 5 segment(s), path 175, direct 175, max excess 0 (VCC_5V segment 0); a necessary detour is not a gratuitous one
  P44-P4 unverified: origin span [170, 0] over 3 part(s); diagnostic, not a threshold
```

- **P1（离宿主脚距离）**：官方 `status=unverified`，counts `{"parts": 3, "segments": 5, "labels": 0, "powerSymbols": 3, "flagsByNet": {"GND": 2, "VCC_5V": 1}}`。live 脚尖欧氏距离诊断：`R1.1`（宿主 `R13.1`）到 `U1.3`（宿主 `U15.3`）脚尖距离 `40.0`，`R1` 本体原点到 `U1.3` 脚尖 `60.0`，`R1.2` 到 `R2.1` 脚尖 `20.0`（未套用已退役的 30–65 机械体距阈）。
- **P2（旗域同形）**：官方 `status=unverified`，counts `{"flagsByNet": {"GND": 2, "VCC_5V": 1}, "labelledPartsByNet": {}}`。live 旗域同形：`VCC_5V` 1 旗全为 `Power-5V` rot `0`（`uniformSymbolName=True`）；`GND` 2 旗全为 `Ground-GND` rot `0`（`uniformSymbolName=True`），符号字形与朝向各自统一，无全板母线、无网络标签。
- **P3（无绕行）**：官方 `status=unverified`，`path 175, direct 175, max excess 0`（`VCC_5V segment 0`）。live 读数：layout 各网段数 `{"VCC_5V": 1, "MID": 1, "OUT": 1, "GND": 2}`，layout 各网实画长 `{"GND": 80.0, "MID": 20.0, "OUT": 40.0, "VCC_5V": 35.0}`，各网弯折数 `{"GND": 1, "MID": 0, "OUT": 0, "VCC_5V": 1}`（`OUT` 40 长 0 弯，`MID` 20 长 0 弯直线共线干路，`VCC_5V` 35 长 1 弯先左直出再向上；`GND` 两段 layout 折线合计 80 长、弯折合计 1，具体为 `U1.2` 脚尖 `(100,470)` 直下 `(100,445)` 长 25（0 弯）与 `R2.2` 脚尖 `(290,500)` 先向右沿脚尖轴直出 30 到 `(320,500)` 再向下 25 到 `(320,475)` 长 55（1 弯）——水平出脚先直出 30 再折向旗标，正是本轮 `_rail_flag_seat` 修复消除脚尖急折的效果）；SVG 非正交边 `0`、交叉点 `0`、跨网短接 `0`、S-22 缺陷 `0`。
- **P4（岛的两维跨度）**：官方 `status=unverified`（stdout `origin span [170, 0] over 3 part(s)`）。live 读数：`originSpanX=170`、`originSpanY=0`，三件原点 `[[100, 500], [210, 500], [270, 500]]`（同一行水平排列，diagnostic only）。

## 8. 记账类型（`accounting`）

- 记账类型：**`automatic`** —— 准确口径为 **`automatic`（上游显式声明后的自动编译落图）**：agent 在上游 `PresentationSpec` 显式给出 `mainPaths`（`U1 —OUT— R1 —MID— R2`）、`userLocks`（`U1(100,500,0)`、`R1(210,500,0)`、`R2(270,500,0)`）、`flagShareGroups`（`GND` 下 `U1.2` 与 `R2.2` 各自本地旗分组）、`textPlacement="native-attr"`、`labelPolicy.highFanout="wire"`（不含 `partTexts`），随后由现有生产编译器自动摆旗、选路径、生成文字位置并经 `preflight → compile → plan → apply` 落图。
- 按 `boardwise-draw` §0A.4 与 §5B 要求如实声明：这**不是**零声明裸 `draw propose` 默认能力，也不是 `reference-replay`；落图后位姿/文字/旗位**零画布手调**（`attributeMoveCount=0`，未调用受守卫 ATTR 位姿微调接口），因此不是 `agent-adjusted`。

## 9. 台账原位更新建议（供 Integrator 合入时定稿，本 worker 不修改热文件）

`tasks/review-line.md` 第 63 行**不需要动**（本批只涉及绘制线 D2，审查线内容与台账无变化）。

`tasks/draw-line.md` 第 16–17 行（当前两行分别为 `- **当前编译链真实读数**：…` 与 `- **候选与 WIP 状态（本地 main，未 push）**：…`）的**精确原位替换全文**如下（Gate 3 最终结论由主代理按全新盲测 critic 与亲看结果定稿；若 Gate 3 已过，将末尾 Gate 3 待裁决句替换为通过结论即可）：

```markdown
- **当前编译链真实读数**：P07 声明型内联与上游 opt-in `enrich_auto_first_draft` 已在 `main`（离线原尺 `P01–P08` + `hiddenA` 显式声明 15/15 过尺；`P07_chain` 裸输入引擎仍 abstain）；`_rail_flag_seat` 水平出脚脚尖急折 S-22 缺口已由 `_lead_starts_along_escape` 守卫修复合入本地 `main`（merge `55df44a`，L2 `release-374a5ed28e` passed），P07 在 `test v4` 既有页 `2e2aa107ff1f4ba7`（`P18`）第 3 轮原生落图机器两关通过（S-22/S-20 离线双过、`min_text_gap=7.43835`、`apply ok=True` 无 `--force`、Protel2 与导出模型 `7/7`、错网负控 `0/1/1/0`、lint `0E/0W/1I skipped=[]`、11 既有页零写入，详见 `docs/verification/d2-p07-native/REPORT.md`），Gate 3 以独立 critic 与主代理亲看裁决为准（由主代理填入最终结论）；MCU 脚映射经 D3 只读侦察裁定：068I/717A 实际资产为 STM32G431RBT6(C431633)，`BOOT0_N` 接 `U1.12(PA0)` 属源网表脚功能冲突而非解析器 bug（证据 `docs/verification/d3-mcu-pinmap/REPORT.md`），原设计应改接 61 还是改网名仍待确认。
- **候选与 WIP 状态（本地 `main`，未 push）**：D1 受控模块 `src/boardwise/engines/eprj3gen.py`、D3 只读侦察证据、D4 `boardwise_draw_workflow` 工作流与 `tools.guard` 前置闸已合入本地 `main`（L2 `release-4621ee418f` 通过，未 push）；D4 原 WIP 分支 `wip/dsh-draw-workflow-unfinished` 保留未删（其有效改动已移植修复合入），`wip/drawapply-carrier-legs-untested` 仍未合入未动。D1 本批交付受控模块（未接 CLI、未跑官方 `format validate` 与原生三关）；D2 中 6 件隔离光耦已在 commit `b143ade` 三关全过（证据 `docs/verification/parity-isolated-opto-1223/`，独立视觉 PASS、14/14 脚、错网变异过），P07 R3 机器两关与原生渲染已完成（`automatic` 上游显式声明后自动编译、零画布手调），Gate 3 独立视觉结论待主代理按盲测 critic 与亲看定稿（定稿前不写成 P07 三关全过）；700AO/P7 未验收锚与「新自动整页须逐案批准」边界不变；不承诺跨题型模板换皮泛化。
```

## 10. 复算入口与残余风险

- 关键跟踪证据文件（均在 `docs/verification/d2-p07-native/` 下）：`r3_preflight.json`、`r3_census_before.json`、`r3_compile_report.json`、`r3_offline_gate.json`、`r3_layout.json`、`r3_plan.json`、`r3_plan_summary.json`、`r3_apply_summary.json`、`r3_mapping.json`、`r3_protel2_audit.json`、`r3_negative_controls.json`、`r3_census_audit.json`、`r3_lint_netlist_page_scoped.json`、`r3_lint_report.json`、`r3_lint_report_unscoped_fullschematic.json`、`r3_p44_report.json`、`r3_post_audit.json`、`r3_render_info.json`、`r3_live_readback_summary.json`、`r3_bridge_readback.json`、`r3_input_hashes.json`，以及 `round2/`（`REPORT_R2.md`、`inputs_presentation.json`、`SHA256SUMS.json`）。
- 主代理 / critic 可复算命令（离线）：设置 `PYTHONPATH` 指向仓库 `src` 后运行 `python docs/verification/d2-p07-native/scripts/protel2_audit.py --mode clean --protel2 E:/boardwise/evidence/d2-p07-native/r3_protel2.net --circuit docs/verification/d2-p07-native/inputs/circuit.json --mapping docs/verification/d2-p07-native/r3_mapping.json --out <临时输出.json>`（期望 `rc=0`、stdout `clean: ok=true netsOK=4/4 pinsPartitionOK=7/7 uniqueIdDesMatch=True multiNetPins=0 unwired=0 ncOK=0/0`）；换 `--mode tamper-expect` / `--mode tamper-protel` 并写不同 `--out` 临时路径复算负控（期望 `rc=1`）。
- 残余风险：
  1. `save.answered.savedVerified=false`（持久性记 `saved_unverified`），但保存后重开焦点回读、Protel2 网表、`.epro2` 导出模型与 PNG/SVG 均一致反映本页 3 件新图元，11 个既有页零改动。
  2. `draw lint` 页级 `L9-board-fill` 1 条 `INFO`（2.3% 填充率）与未过滤网表来自既有页 `ebcec80076a7659e` 的 `JCAM501` `ERROR` 均属既有生产规则口径，已如实分列、未掩藏未删改。
  3. 落图为单组 3 件 P07 最小电路（`U1`/`R1`/`R2`）在整页 `A4` 图幅上的局部左中排布，不代表跨题型整页泛化能力；`U1.2` 竖脚的 `GND` 脚名由 native 符号自身竖排绘制（native symbol art 固有属性，非本批添加文字）。
  4. Gate 3 视觉关按 `boardwise-draw` §5B 必须由全新盲测独立 critic 与主代理亲看裁决，本报告不作视觉通过声明。

## 11. Gate 3 独立视觉终稿与主代理独立复核（Integrator 填入）

**Gate 3 视觉裁决：PASS（独立盲测 critic PASS + 主代理亲看 PASS；整页三关全部通过，记账 `automatic`＝上游显式声明后编译、零画布手调）。**

### 11.1 全新盲测独立 critic（§5B）
- 成员：`memberId=9be5ca59-9d9a-437f-a64f-4c904dd3e13e`（全新上下文，非实现者，未读过 R1/R2 结果，输入未提示 S-20 也未预设电阻姿态）。
- 裁决：**`VERDICT: PASS`**（完整逐字原文见 [VISUAL_CRITIC_R3.md](VISUAL_CRITIC_R3.md)）。
- 要点：`S-01…S-22` 全部适用硬项 PASS（`S-20` 实测 `dx=0`、位号左上正上方/值左下正下方，`S-22` 7/7 首段沿朝外轴直出且 3 旗挂点偏差 0），P7 清单适用项全 PASS（`判废理由：无`）。

### 11.2 主代理亲看原生 PNG 与亲手复跑对账
- 主代理用 `read_image` 亲看 `E:\boardwise\evidence\d2-p07-native\p07_r3_native_final.png`（SHA-256 `0ff183ec397d54832f393e335d16dc7510fcc6afa78065257a53ae30abb38777`，363394 B，与 builder 报告一致）：
  - ① 功能归属：`U15`（A3144 霍尔）供电接地与 `VOUT` 经 `R13`/`R14` 串联到地的负载支路，单岛一眼可辨；
  - ② 同类一致性：两只 `1k` 同向水平共线等节距，位号均在左上正上方、值 `1k` 均在左下正下方；两面地旗同形同向各自本地回流，电源旗 `VCC_5V` 横杠在上字清晰；
  - ③ 拐点/穿越：仅 2 处自然入旗/入地 L 弯（`VCC_5V` 先横 10 后上 25；末端 `R14` 后先向右平出 30 再下折 25），其余全为直铜（`OUT` 40、`MID` 20、`U15.2` 直下 25），0 跨网交叉、0 穿本体、0 脚尖急折、0 裸桩；
  - ④ 读向：左电源→霍尔→右出 `VOUT`→两只电阻→地旗，左进右出自然；远离右下标题栏，文字互不压叠。主代理独立同意 `Gate 3 PASS`。`U15` 内 `GND` 脚名竖排属该库符号 native symbol art 自身绘制，非添加文字。
- 主代理在独立进程对 `scripts/protel2_audit.py`（未改一字节）复跑四模式（`--out` 写临时文件，输入用 R3 的 `r3_protel2.net` 与 `r3_mapping.json`），实测：
  - `run0 clean`: `rc=0 ok=True nets=4/4 pins=7/7 desMatch=True`
  - `run1 tamper-expect`: `rc=1 ok=False nets=2/4 pins=3/7 desMatch=True`
  - `run2 tamper-protel`: `rc=1 ok=False nets=2/4 pins=3/7 desMatch=True`
  - `run3 clean`（恢复）: `rc=0 ok=True nets=4/4 pins=7/7 desMatch=True`
- 分支与落图边界复核：R3 分支相对 `55df44a` 改动的 26 个文件全部位于 `docs/verification/d2-p07-native/` 下，零容器/PNG 入库，closeout `ok=true`；R3 零新建页（沿用 R1 创建、R2 已清空的自建页 `2e2aa107ff1f4ba7`）、零 `draw discard`、零 `attributeMoves`；11 个既有页结构指纹/器件数/命名网分配均未变（仅无名自动铜网编号 `NET<n>` 位移，连接分区不变，已在 `r3_census_audit.json` 记录）。

### 11.3 透明披露：R3 一次只读脚本笔误与 548P126 本地回放影响
- R3 builder 披露：首次锁内脚本在 `apply` 已成功完成后，于本地只读阶段保存 Protel2 哈希时因变量别名笔误中断；随后只重跑只读回读与渲染，**未重跑 `plan`/`apply`**，两次 `UniqueId` 映射完全一致（`r3_mapping.json` 与 `r3_apply_summary.json` 已对得上）。
- `_rail_flag_seat` 引擎修复（merge `55df44a`）顺带改变了本机 gitignored `evidence/548P126` 的历史回放读数：P43 原几何实测含 **5 处 S-22 脚尖急折缺陷**，本修复消除了其中 3 处 25 长轨/地旗引线（`U1.64`、`U1.1`、`C1.1`），剩余 2 处 30 长引线（`C1.2`、`R1.2`）属另一旗位路径未在本批扩项修改；P43 `pinTipsIdentical=True`、`ok=True`、20 声明脚分区与 NC 核对均不变，WiFi 回放 `geometryEqual=True` 完全不变。
- 按 618/620A 合同纪律：真实重跑 `replay.py` 刷新了本地 `replay/result.json`（新实测几何），`PROVENANCE.md` 更新了 `engineSha256` 与当前实测几何哈希字段，并将 `status` 如实写为 **`not-replayable`**（历史 `geometrySha256` 原样保留作事实，绝不覆写历史指纹冒充重放一致）。
- 实测复跑 `release_check.py focused tests/test_620a_replay_engine_current.py tests/test_618_p126_provenance.py tests/test_548p140_local_evidence_guards.py`（轮次 `focused-6ea3bfa2fb`，原结果保留）：**`3 failed, 15 passed`**——`test_620a` 2/2 全过、`test_548p140` 全过，`test_618` 的输入哈希钉与 20 脚分区/NC 钉通过，红的 3 条精确为 `test_the_record_does_not_claim_the_original_argv_was_kept`（`status` 非 reference-replay）、`test_the_record_agrees_with_the_stored_result_and_the_original_reports`（历史几何不等于当前重放）、`test_p43_still_replays_to_the_recorded_geometry`（历史几何指纹钉）。依 620A「不得改 `test_618` 来掩盖失败」纪律未改该测试断言，待岳裁定是否授权刷新历史基线测试或改其状态分支。

**三关总结论：R3 P07 编译自审闸 PASS（compile/lint `0E/0W/1I` 且页级 `skipped=[]`）、逐脚连通回验 PASS（Protel2 与导出模型 7/7、错网负控先红后绿、Lead 复跑一致）、视觉自审与独立视觉 PASS。光耦部分在 `b143ade` 已通过三关（`agent-adjusted`）。**