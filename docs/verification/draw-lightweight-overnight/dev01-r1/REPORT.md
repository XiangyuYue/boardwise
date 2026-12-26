# DRAW-DEV01-R1 报告 — DEV-01 USB-C 5V 电源保护电路唯一责任首画

## 1. 结论与最佳推荐
- **最佳推荐 `pageUuid`**：`922ce90683e3908e`（第 2 轮，`--case dev01-r2`，宿主新建空白页位于 `Schematic11`，页名 `P13`）。
- 真机落图：`draw plan` `rc=0 / ok=true / outcome=planned`（0 座位调整）；`draw apply` `rc=0 / ok=true / outcome=applied`、`guardsProblems=[]`、`persistence=saved_unverified`（14 器件全部落页并保存渲染）。
- 第 2 轮目录：`E:/boardwise/.tmp_a_side/lightweight_overnight/dev01/r2`（提案 `E:/boardwise/.tmp_a_side/lightweight_overnight/dev01/proposal_r2.json`）。
- 第 1 轮目录：`E:/boardwise/.tmp_a_side/lightweight_overnight/dev01/r1`（`pageUuid=5ff0c0bb59655008`，提案 `E:/boardwise/.tmp_a_side/lightweight_overnight/dev01/proposal_r1.json`）。
- **关于第 2 轮 `phase1_receipt.json` 中 `ok:false` 的如实说明**：`run_host_apply.py` 在 `draw apply` 成功并落盘 `apply_render.png`/`plan.json`/`layout.json` 后，进入其脚本末尾附加的 live `edit plan --move` 演示段，撞到外层 `swarm_task.py lock-run --command-timeout-seconds 310` 保护超时被正常收束退出（`rc=124`），因此脚本末尾的 `rcpt["ok"]=True` 未写入。按任务书口径以 `drawPlan.ok==True` 与 `drawApply.rc==0/outcome=="applied"` 为准，两项均满足。`r2` 目录内 `move_*` 文件数为 **0**，证明 `edit preview`/`edit apply` 从未在该页执行，活页保持 `draw apply` 原样，与 `apply_render.png` 完全一致，未发生后续器件位移。第 1 轮 `liveMoveOk=false`（36 次尝试均未 apply），活页同样未位移。

## 2. 电路拓扑理解与分组思路
- **电路理解**：`J1` Type-C 输入 → `CC1`（`J1.A5`/`R1.1`/`U2.1`/`U2.6`）与 `CC2`（`J1.B5`/`R2.1`/`U2.3`/`U2.4`）经 `R1`/`R2`（5.1k）下拉到 `GND`、`U2`（USBLC6-2SC6）ESD 保护；`VBUS`（`J1.A4B9`/`J1.B4A9`/`D1.1`/`U2.5`/`TP1.1`/`U1.5`/`R3.1`/`R4.1`）经 `D1` TVS 与 `TP1` 测试点后进 `U1`（WS4612 负载开关）`IN`；`U1.1` 输出 `5V_OUT` 到 `J2.3`、`J3.1`、`R5.1`、`TP2.1`；`R5`(1k)+`LED1` 串联作 `5V_OUT → GND` 指示灯支路；`R3` 为 `EN` 上拉到 `VBUS`（`EN`：`U1.4`/`R3.2`/`J2.1`），`R4` 为 `PG`（`U1.3` FLG#）上拉到 `VBUS`（`PG`：`U1.3`/`R4.2`/`J2.2`）；`J2` 4P 排针序 `EN/PG/5V_OUT/GND`，`J3` 2P 端子 `5V_OUT/GND`。
- **实测脚位姿态选择**（严格按 `dev01-pin-facts.md`）：
  - `J1` 用 `rotation=0, mirror=true`：信号列朝右朝电路，实测 `A5(CC1)` 在 `y+25`（上）、`B5(CC2)` 在 `y-35`（下），与 `U2` `rotation=0, mirror=false` 左侧 `pin1(CC1)` 在上（`y+10`）、`pin3(CC2)` 在下（`y-10`）顺序一致，CC1/CC2 平行无交叉进入 ESD；左侧 4 个 EH 外壳 GND 脚朝左自然共簇成 1 面地旗。
  - `U2` 左/右同名 I/O（1/6 为 CC1、3/4 为 CC2）由布线器绕本体上方/下方画成干净矩形外拱连接，内部原生 PNG 亲看工整无交叉。
  - `R1`（`rot=90` 在上）/`R2`（`rot=270` 在下）分别就近挂在 CC1/CC2 旁到本地地旗；`D1`（`rot=270`，K 上 A 下）与 `TP1` 放在输入下方净空区成保护小组。
  - `U1` 用 `rotation=180, mirror=false`（不镜像符号）：`IN(U1.5)` 在左下、`OUT(U1.1)` 在右下形成同高度（`y=460`）左进右出功率主线，`PG(U1.3)` 在右上就近接 `R4` 上拉与 `J2.2`，`EN(U1.4)` 在左上经顶部的 `R3` 上拉桥接 `J2.1`。
  - 第 2 轮 LED 支路改水平：`R5(rot=0)` 在左、`LED1(rot=180)` 在右正对，实测原生图上 `R5.2–LED1.1` 为 25 单位一根水平直线（第 1 轮误将 `R5` 设为 `rot=180` 使 `R5.2` 落在远离 LED 的左侧，产生 105 绕环，第 2 轮已修正）。
  - 第 2 轮对全部器件设 `valueVisible=false`：原生宿主连 IC/连接器的长型号串也随之隐藏，消除了第 1 轮 `WS4612EDA-5/TR`/`TYPE-C-31-M-12` 等长串与电源旗名的叠加，位号与符号仍完整清晰。

## 3. `pin-flags` vs `cluster-flags` 对比结论（离线 + 真机）
- 离线扫描半径 35/40/45/55/70/80/85/115：
  - **半径 ≥70 在本电路输入区全部失败**（测试组中多组 `ok=false`），报 `round 2 copper deadline reached at net CC1`（42s 预算耗尽）：`cluster-flags` 并查集把 `J1` 周边 GND/VBUS 脚跨走廊并成大簇，簇内铜线先画成「栅栏」封住 `J1→U2` 的 CC1/CC2 走廊，导致 CC1 在预算内布不通。`B_cl70` 另出现过 `PG` `detour ratio exceeded` 与 `netlist-partition-mismatch`（已排除，未上真机）。
  - **小半径 `cluster-flags`（35–45）稳定 `ok=True`**：能把 `J1` 左侧 4 个相邻 EH 外壳 GND 脚并为 1 面旗（GND 旗从 14 降到 13），GND 铜线从 190 降到 115，且不会像大半径那样拉跨走廊地线；对彼此曼哈顿距离 >40 的 `5V_OUT`/`VBUS` 引脚仍各自放本地旗（输出 5 脚、VBUS 8 脚）。
  - **`pin-flags` 最快最稳**（2–6s），`ok=True`、`detour=0`，但 GND 14 面、总旗 27 面，且没有簇内共地铜线，满屏旗偏多。综合选 `cluster-flags` + `railClusterRadius=40`（两轮真机均用此配置，均 `ok=True`、0 硬违、`detour-last-resort=0`）。

## 4. 各轮实测指标与亲眼 PNG 评价

| 指标 | 第 1 轮 (`5ff0c0bb59655008`) | 第 2 轮 (`922ce90683e3908e`，最佳) |
| --- | --- | --- |
| `draw plan` rc / ok / outcome | `0 / true / planned`（13.0s，adjustments 0） | `0 / true / planned`（13.3s，adjustments 0） |
| `draw apply` rc / outcome / guards | `0 / applied / 0 problems`（46.8s） | `0 / applied / 0 problems`（114.8s） |
| 宿主新页（均在 `Schematic11`） | 新建空白页 `5ff0c0bb59655008` | 新建空白页 `922ce90683e3908e`（页名 P13） |
| 总铜线长 / 最长单段线 | 1595 / 165 | **1465** / 200 |
| 旗数量（GND / VBUS / 5V_OUT） | 26（13 / 8 / 5） | 26（13 / 8 / 5），分布更疏朗 |
| `CC1` / `CC2` 线长 | 310 / 350 | 310 / 350（平行直进无交叉） |
| `EN` / `PG` / `LED_A` 线长 | 435 / 135 / **105（绕环）** | **400 / 130 / 25（水平直线）** |
| `detour-last-resort` notes 数 | 0（有 2 条 `detour-relaxed` CC2/EN） | 0（同 2 条 `detour-relaxed` CC2/EN） |
| `layout.labels` / 硬违 (`hardViolations`) | `[]` / `[]` | `[]` / `[]` |
| 离线官方 CLI 准入（`--page-box 0,0,1170,825`） | `rc=0, sum.ok=true, labels=0, hard5=0` | `rc=0, sum.ok=true, labels=0, hard5=0` |
| `liveMove` 尾段结果 | `liveMoveOk=false`（0 移动 apply） | 外层 310s 超时收束，0 个 `move_*` 文件，0 移动 apply |

- **第 1 轮亲眼 PNG 评价**：CC1/CC2 平行短直、CC 下拉清楚，PG 上拉与 PG 走线干净；但 `R5` 旋转错误使 `LED_A` 从 R5 左侧绕到右侧形成 105 回路；`5V_OUT` 5 面旗挤在 U1 右下/TP2/J2 一带，旗名 `5V_OUT` 压 `TP3` 位号、与 `J21` 位号相贴；一面 `VBUS` 旗名压 `U1` 的 `WS4612EDA-5/TR` 型号串；整体文字拥挤。
- **第 2 轮亲眼 PNG 评价**：电路按「左 USB-C → CC/ESD → 中负载开关与上拉 → 右排针/端子/指示灯」分区可读；CC1/CC2 平行短直、U2 本体上下外拱规整；`EN` 为顶部水平架空矩形桥（无大 U 回环、不跨异网线）；`PG` 短直；`R92(R5)→LED6(LED1)` 为 25 单位一根水平直线到 LED 再接地旗；`TP4`（VBUS 测试点）与 `D37`（TVS）周边干净；无压断线、无大回环、标题栏完全避开。

## 5. 最佳轮残余瑕疵（不隐瞒）
1. `J26`（源 `J3`）pin1 的 `5V_OUT` 旗名与 `J26` 位号紧邻相贴（读作 `5V_OUT` 与 `J26` 相连字样，需细看区分）；`R92`（源 `R5`）左侧 `5V_OUT` 旗名位于位号正上方，间隙偏小。
2. `U50` 右侧 `5V_OUT` 旗与 `U51` pin5 `VBUS` 旗在宿主上呈竖排文字（旗旋转所致），`J1` 右侧个别 GND 旗名与本体边缘间隙仅约 1 单位（模型报 4 条非自配 `soft text-overlap` 擦边，原生图上未压断线，仍可辨识）。
3. `TP5`（源 `TP2`，`5V_OUT` 测试点）摆在右上净空区，靠同名 `5V_OUT` 旗与输出连接，几何上离 `5V_OUT` 主干略远；`EN` 跨 U1 顶部的水平段约 200 单位，可进一步通过调整 J2 朝向/座位缩短。
4. 关工程磁盘重载、宿主 `Protel2` 逐脚对拍终验按任务书留给主代理统一串行执行（本代理未做任何关工程/重开/CUA/Protel2 操作）；`draw apply` 自带 `persistence` 字段为 `saved_unverified`。宿主按项目位号池重编号（第 2 轮 `J24`←J1、`D37`←D1、`U51`←U2、`R88/R89`←R1/R2、`U50`←U1、`R90/R91`←R3/R4、`J25`←J2、`J26`←J3、`R92`←R5、`LED6`←LED1、`TP4`←TP1、`TP5`←TP2），终验请按坐标/UniqueId 映射。

## 6. 纪律与安全声明
- 全程只读 `s2_r0` 下点名的 3 个文件（`circuit.json`/`presentation.json`/`profiles.json`），未 `ls` 该目录、未读其它校准产物、未碰 `easyedatool` 或 B 侧文件。
- 未改 `src/`、`tests/`、`contracts/`、SKILL、`AGENTS.md` 等任何引擎或共享文件；未跑 pytest；草稿与离线输出全在 worktree 外 `E:/boardwise/.tmp_a_side/lightweight_overnight/dev01/work/`。
- 真机写只经外层 `lock-run --name bridge-real` 串行执行，只写 V4 `test v4` 下 `sch.doc.new` 新建的 2 个空白页（均落 `Schematic11`），从未打开/修改 `Schematic2/3/4/6` 参考页或已有 P1–P10 页。
- 参考页磁盘 SHA-256 只读复核：共核对 19 个 .esch2 文件，落图前快照与交卷时磁盘 SHA-256 **全部一致（未改动）**（复核结果 refSame=true）。
- 未重启立创 GUI、未拉起 `lceda-pro.exe`、未用 `taskkill`、未 `sys.set_document_source`、未做任何 CUA 点击/按键或关工程/重开操作。第 2 轮外层 `lock-run` 超时仅终止其自身保护的 `run_host_apply.py` 子进程树并释放锁。
