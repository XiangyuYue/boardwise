# GEN-A-DRAW 电路 A（双路 NPN 低边驱动）责任绘图子代理交付报告

- 任务：GEN-A-DRAW（唯一责任绘图子代理，轻量 agent-adjusted 路线）
- Worktree / 分支 / 基线：`E:/boardwise/.tmp_wt/GEN-A-DRAW` / `swarm/gen-a-draw` / `b78eb514d1901aeca7ab2e688655a0625fe2166b`（LW8 已合并）
- 电路输入（纯净只读）：`E:/boardwise/.tmp_a_side/lw8_inputs/gen02_driver/{circuit.json,presentation.json,profiles.json}`（16 件、9 网、`nc=[]`）
- 草稿与提案临时目录（worktree 外）：`E:/boardwise/.tmp_a_side/lightweight_overnight/gen_work/genA_driver/`
- 真机运行产物目录（worktree 外）：`E:/boardwise/.tmp_a_side/lightweight_overnight/gen_runs/genA_driver/r1`、`.../r2`

## 1. 推荐最佳轮与页面身份（供主代理串行重载 Protel2 终验）

- **推荐最佳轮：第 2 轮 r2**
- **最佳 `pageUuid`：`7acf64ee099f1f79`**（页名 `P21`）
- **最佳 `diskEsch2Path`：`E:\LC Project\test V4\sch\Schematic11\p21.esch2`**
- 最佳页落盘 `.esch2` SHA-256（apply 脚本保存后读数）：`730ab56a077285deffca194e0a0fa0a9ec8db73f60d4f6eeccb45378e2cb3548`
- 最佳页父页：`Schematic11`（parentUuid `0ac57612ace0eb09`），新建空白页非 Sheet 组件数检查 0（`emptyCheck.nonSheetComponents=0`）
- 目标工程：`test v4`（r1/r2 回执 `r1.projName="/test v4", focused=true`；wrapper 内部键 `steps.r1` 是「r1 阶段检查」编号，非本电路轮次 r1）
- `phase1_receipt.json`：`ok=true`、`drawApply.outcome="applied"`、`save.saved=true`、`protectedDiskOk=true`、`protectedShaViolations=[]`

## 2. 全部真机轮次新建页 UUID 清单（含采用/未采用状态）

| 轮次 | `--case` | 新建页名 | 新建页 `pageUuid` | 父图页 | `diskEsch2Path` | `diskEsch2Sha256` | 结果与采用状态 |
| --- | --- | --- | --- | --- | --- | --- | --- |
| r1 | genA_r1 | P20 | `5a9955aaf04d5d3b` | Schematic11 | `E:\LC Project\test V4\sch\Schematic11\p20.esch2` | `b19dab4035df30b60efa8b3ee9f809a0a6da7837a1050e577164ac19e23d4055` | 落图+保存成功（`receipt.ok=true`）；视觉有 J4 左侧绕线走廊与 GND 旗叠挤，**未选为最佳，保留在宿主未删** |
| r2 | genA_r2 | P21 | `7acf64ee099f1f79` | Schematic11 | `E:\LC Project\test V4\sch\Schematic11\p21.esch2` | `730ab56a077285deffca194e0a0fa0a9ec8db73f60d4f6eeccb45378e2cb3548` | 落图+保存成功（`receipt.ok=true`）；**推荐最佳** |

补充说明（未产生新页的本地调用失败，如实披露）：在正式 r2 前有一次本地调用，因调用方精简 env 的 `Path` 漏带 PowerShell 目录导致 `swarm_task.py lock-run` 内部 `CreateProcess` 报 `FileNotFoundError [WinError 2]`，0 秒内退出、未拿到 `bridge-real` 锁、未进入 wrapper、未创建任何页面（无 pageUuid）。随后补齐与 r1 相同的完整 Windows env 原样重发上述正式 r2，一次成功（84s）。除两次正式落图外**没有第 3 轮真机**。

## 3. 各轮离线筛选与真机 `draw plan` / `draw apply` 实测读数

### 离线筛选过程（纯离线，`BOARDWISE_NO_AUTO_DAEMON=1`、`PYTHONPATH=E:\boardwise\src;E:\boardwise`）
- 首轮参数化家族因自身脚本偏移只加给外围件导致 J4 贴住电阻脚尖而失败；修正后定位到 4P 排针 `J4.2` 为内侧脚，在若干朝向下 GND 旗 glyph 障碍框贴近 pin2 出口使 `_al_stem_options` 为 0。
- 用 stem 非空预筛 + 完整规划找到 `J4` `rot180` 家族可解姿态，并用**官方 CLI `draw plan`** 复核 4 个候选全部 `rc=0, sum.ok=True, labels=0, detour-last-resort=0, detour=0, maxPartMove=0`。r1 选 `cand0`（J4 rot180 mirror=true, ch2top）。
- r2 把 J4 改为 `rot180, mirror=false`（信号脚朝右）并扫 `jx∈{160,170,185}, jy∈{455,465,475}` 7 个变体，**7 个变体官方 CLI 全部 `ok=True, labels=0, lr=0, det=0`**；按 IN1+IN2 线长最短选 `(185,455)`（`proposal_r2.json`）。
- 诚实更正：r2 离线筛选脚本读 `L.get("power_symbols")` 统计非零角度旗标数时，因 `layout.json` 序列化键名不是该字段而得到空列表，故打印出的 `gndNon0=0` 不可当作「全部旗标 rot=0」的机器证据；本报告对旗标与视觉的结论一律以**真机原生 PNG 亲眼审图**为准。

### 真机轮次读数

| 指标 | r1（P20） | r2（P21，最佳） |
| --- | --- | --- |
| live `draw plan` | `rc=0, ok=True, sec=5.3` | `rc=0, ok=True, sec=5.4` |
| `layout.json` `labels` 数 | 0 | 0 |
| `layout.json` `notes` 数 / 含 `detour` 条数 | 5 / 0（last-resort=0） | 5 / 0（last-resort=0） |
| `draw apply` | `rc=0, outcome="applied", sec=61.0, guardsProblems=[]` | `rc=0, outcome="applied", sec=60.3, guardsProblems=[]` |
| `stageTimingsMs` | `{"preconditionsMs":3021,"partsMs":15742,"attributesMs":9591,"pinReadbackMs":1311,"wiresMs":8100,"flagsMs":12734,"verifyMs":6581,"saveMs":245,"renderMs":3213}` | `{"preconditionsMs":2984,"partsMs":15305,"attributesMs":9731,"pinReadbackMs":1539,"wiresMs":8056,"flagsMs":11687,"verifyMs":7150,"saveMs":235,"renderMs":3108}` |
| `sch.doc.save` | `rc=0, saved=True, err=""` | `rc=0, saved=True, err=""` |
| wrapper 总墙钟（含拿锁与渲染） | 85 s | 84 s |
| `protectedDiskOk` / `protectedShaViolations` | `True` / `[]` | `True` / `[]`（含对 r1 P20 在内的既有页保护） |
| 铜线总长 / 信号网线长（按 `layout.json segments` 累计） | 755 / 710 | 775 / 730 |
| 各信号网线长 | IN1=155, IN2=225, B1=50, B2=50, CH1_C=110, CH2_C=110, LED_A=10（另 VBUS 旗 stub 合计 45） | IN1=155, IN2=245, B1=50, B2=50, CH1_C=110, CH2_C=110, LED_A=10（另 VBUS 旗 stub 合计 45） |

## 4. 每轮亲眼审原生 PNG 的自纠记录

两轮均用图像读取工具亲眼查看了宿主原生渲染 PNG（r2 即提交的 `best_native.png`），逐区域核对：

### r1（P20）亲眼看图结论
1. 电气极性：`D30/D29`（源 `D2/D1` SS14）阴极横杠在上方接 VBUS 旗、阳极在下接集电极节点，K→VBUS、A→CH_C 正确；LED `D31` 阳极在上经 `R89`（1k）接 VBUS、阴极在下接地旗，正确；S8050（`Q14/Q13`）B 左、C 上、E 下，未镜像错脚。
2. 对称与紧凑：上下两路通道同姿态纯平移，基极 1k 电阻正对 B 脚（30 单位直连）、10k 下拉就近挂基极节点且 GND 旗朝下、发射极直下 GND 旗、集电极竖直直连二极管 A 并向右 T 接端子 pin2；阻容值（1k/10k/100nF）与 SS14 文字清晰可读；C1 滤波电容 VBUS 朝上、GND 朝下贴近电源入口侧，LED 支路 R5-D3 串联间距 10 单位、远离信号走廊；标题栏 S-01 禁区 0 侵入。
3. **发现问题（触发 r2 自纠）**：`J20`（源 `J4`）用了 `mirror=true` 导致信号/GND 脚朝左、背向右侧基极电阻，IN1/IN2 只能绕到排针左侧形成两条高约 250 单位的平行竖线走廊（IN2 线长 225），视觉上像绕排针回环；同时 `J20` pin3/pin4 的 GND 旗标挤在排针左上角，其中一个横躺（进程内 `L.power_symbols` 实读 `rotation=90`）与相邻 glyph 贴叠，并紧贴信号竖线。r1 自评 **78/100**。

### r2（P21，最佳）自纠验证与亲眼看图结论
1. 针对 r1 问题把 `J4` 改为 `rot180, mirror=false`（不镜像，信号脚朝右正对 R1/R3 方向）并放在 `(185,455)`：**绕排针左侧的长回环走廊完全消失**，所有信号线从排针右侧出线再分流；pin1（IN1）向右短出后向下直入下行 `R90`（源 `R1`），pin2（IN2）向右短出后经一条干净竖线向上到上行 `R92`（源 `R3`），IN1 线长维持 155，IN2 为 245（+20 换来排针朝向和布线顺直，总线长仅 775 vs 755），全程 0 网络标签、0 detour note。
2. `J24`（源 `J4`）GND pin3/pin4 旗标改到排针右侧区域，不再与左侧绕线叠压；肉眼可见两只地旗紧挨排针 3、4 脚右侧，其中上方那只 glyph 朝向上方、两只彼此间距较近——这是 10 单位脚距 4P 排针双 GND 邻接在 `pin-flags` 下仍未完全消掉的轻微拥挤（见未解决瑕疵）。
3. 上下两路（上行 CH2：`Q16/R92/R95/D33/J23`；下行 CH1：`Q15/R90/R91/D32/J22`）严格同 rotation 平移工整，信号流「控制排针 → 基极电阻 → NPN 低边开关 → 集电极/续流二极管/负载端子」从左到右清晰可读；电源输入、滤波、测试点在左上整齐一排，指示灯支路在左下独立成小区不穿插信号走廊。

### 最佳页（r2）位号映射表（宿主项目全局自动编号，供 Protel2 对拍映射）
注意：因 `Schematic11` 所在工程已有其它页器件，宿主为新建页分配了工程内不重复的全局新位号（非 J1..J4 原号），但 `specId` 与电路位号一一对应，`apply_result.json` 已实测记录映射如下：

| 电路位号 (`specId`) | 宿主位号 (r2 / P21) | 值 | 放置坐标与姿态（模型坐标） |
| --- | --- | --- | --- |
| C1 | C61 | 100nF | (170,745) rot270 mirror=false |
| D1 | D32 | SS14 | (370,450) rot270 mirror=false |
| D2 | D33 | SS14 | (370,710) rot270 mirror=false |
| D3 | D34 | KT-0603R | (80,315) rot90 mirror=false |
| J1 | J21 | KF301-2P | (100,745) rot0 mirror=false |
| J2 | J22 | KF301-2P | (450,405) rot0 mirror=false |
| J3 | J23 | KF301-2P | (450,665) rot0 mirror=false |
| J4 | J24 | I2C_4P_HDR | (185,455) rot180 mirror=false |
| Q1 | Q15 | S8050 | (360,360) rot0 mirror=false |
| Q2 | Q16 | S8050 | (360,620) rot0 mirror=false |
| R1 | R90 | 1k | (300,360) rot0 mirror=false |
| R2 | R91 | 10k | (335,320) rot270 mirror=false |
| R3 | R92 | 1k | (300,620) rot0 mirror=false |
| R4 | R95 | 10k | (335,580) rot270 mirror=false |
| R5 | R96 | 1k | (80,365) rot270 mirror=false |
| TP1 | TP6 | TP-5003 | (240,745) rot270 mirror=false |

r1（P20）对应位号映射（备查）：

| 电路位号 (`specId`) | 宿主位号 (r1 / P20) | 值 | 放置坐标与姿态 |
| --- | --- | --- | --- |
| C1 | C60 | 100nF | (170,745) rot270 mirror=false |
| D1 | D29 | SS14 | (370,450) rot270 mirror=false |
| D2 | D30 | SS14 | (370,710) rot270 mirror=false |
| D3 | D31 | KT-0603R | (80,315) rot90 mirror=false |
| J1 | J17 | KF301-2P | (100,745) rot0 mirror=false |
| J2 | J18 | KF301-2P | (450,405) rot0 mirror=false |
| J3 | J19 | KF301-2P | (450,665) rot0 mirror=false |
| J4 | J20 | I2C_4P_HDR | (265,465) rot180 mirror=true |
| Q1 | Q13 | S8050 | (360,360) rot0 mirror=false |
| Q2 | Q14 | S8050 | (360,620) rot0 mirror=false |
| R1 | R85 | 1k | (300,360) rot0 mirror=false |
| R2 | R86 | 10k | (335,320) rot270 mirror=false |
| R3 | R87 | 1k | (300,620) rot0 mirror=false |
| R4 | R88 | 10k | (335,580) rot270 mirror=false |
| R5 | R89 | 1k | (80,365) rot270 mirror=false |
| TP1 | TP5 | TP-5003 | (240,745) rot270 mirror=false |

## 5. `valueVisible` 设置（两轮一致）

- 设 `true`：`C1, R5, R1, R2, D1, R3, R4, D2`（R1/R3=1k、R2/R4=10k、R5=1k、C1=100nF、D1/D2=SS14；原生渲染均清晰可读、无压字）
- 设 `false`：`J1, J4, D3, Q1, J2, Q2, J3, TP1`（避免长型号/封装名挤占走廊，隐藏后符号旁仅留简洁位号，画面干净）
- 未写 `netPolicies`；`railMode="pin-flags"`；所有坐标为 5 倍数。

## 6. 未解决瑕疵与诚实自评分

- **最佳 r2 自评分：86 / 100**（r1 自评 78 / 100）。
- 保留未消除的轻微瑕疵：
  1. 4P 排针 `J4`（宿主 `J24`）pin3/pin4 两只 GND 旗标在右侧彼此挨得较近、上方一只旗标朝上，放大看略显紧凑（无导线穿本体、引擎物理/电气闸通过，属 `pin-flags` 10 脚距双地脚几何固有拥挤）。
  2. 电路整体紧凑聚在图纸左半部（器件与旗标集中在约 x∈[50,460]、y∈[240,780]），右半页留白较多；这是紧凑优先与不跨区拉长线取舍的结果。
  3. `IN1`/`IN2` 铜线长 155/245 单位（>100），与黄金板 S-12「长网断线打标签」参考值不同——这是本任务明确禁用 `netPolicies` 且要求 `layout.labels` 为空的合同所致，属按任务合同执行。
- 按主代理分工，本子代理**未自行做关闭/重开工程重载与宿主 Protel2 对拍**（重载终验由主代理串行执行）；以上连通与极性结论基于电路事实核对、引擎连通/物理闸通过（`plan.ok=True`）、`draw apply` 通过（`guardsProblems=[]`、`outcome=applied`）及原生 PNG 亲眼核对，最终重载 Protel2 结果以主代理验收为准。

## 7. 纪律与红线确认

- 只写 `test v4` 的 `Schematic11` 下由授权 wrapper 新建的两张空白页 `P20`（`5a9955aaf04d5d3b`）和 `P21`（`7acf64ee099f1f79`）；未打开、未修改、未删除任何已有页。
- **确认未触碰 `P14`（`7f2b02953860f950`）、`P16`（`3d88501cd7d4bbb0`）、`P1–P6` 与参考页 `Schematic2/3/4/6`**：两轮 wrapper 对全部既有受保护 `.esch2`（含 `Schematic2/3/4/6` 与 `Schematic11` 全部既有页）做前后磁盘 SHA-256 对拍，结果均为 `protectedDiskOk=True`、`protectedShaViolations=[]`（r2 运行后 r1 的 P20 磁盘 SHA 亦保持不变）。
- 全程真机写仅通过 `lock-run --name bridge-real` 包裹的 `run_host_apply_gen_safe.py`；未自行调用 `bridge call` 写动作、未用 `sys.set_document_source`、未 CUA 操作立创 GUI、未启动/关闭/重启 `lceda-pro.exe`、未 `taskkill`、未 kill/重启 bridge daemon、未关闭重开工程。
- 只停过两个自己写的、陷入长扫描的草稿 Python 进程（`j4_twostage.py`，非真机/非 daemon/非宿主），交卷时无本任务遗留后台探针进程。
- 严格遵守 A/B 与横评信息隔离：未读取/接触任何 `easyedatool`/`easyeda-agent`、`.tmp_b_side`、`ref-compare-lightweight`、其它电路输入目录（含射极跟随器）、`sealed/`/`result_*`/`expected_pins*`/`cmp_*`、历史提案/PNG 答案及另一绘图代理的 worktree/脚位表；未浏览 `lw8_inputs` 父目录清单。
- 未修改 `src/`、`tests/`、`cli.py`、`agentadjusted.py`、任何引擎文件、共享 SOP 文档或共享 `run_host_apply_gen_safe.py`（探索期进程内临时调小 `_AL_TIME_BUDGET` 仅用于快速放弃慢例，胜出提案均经未改动的官方 CLI 与真机 live 规划复核通过）。
- git 仅在本任务白名单目录内显式 `git add` 具体文件并提交，不 push、不 merge、不动 `.boardwise-task.json`；草稿临时文件全部在 worktree 外。
