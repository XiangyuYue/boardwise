# DRAW-DEV02 — DEV-02 唯一责任绘图子代理轻量链真机落图与看图自评报告

- 批次：轻量化通宵转型 Wave 2 / DRAW-DEV02
- 角色：DEV-02 唯一责任绘图子代理（builder），只画图、不改引擎代码（src/、tests/ 零改动）。
- 任务 worktree：E:/boardwise/.tmp_wt/draw_dev02，分支 task/draw-dev02，基线 1cb4a82364401e6074bc16677b0a4b21c928affb。
- 预算止损说明：离线座位筛选耗时超预期，接近任务书 35 分钟墙钟预算线后按 AGENTS.md「接近上限必须交回、不扩项续命」主动止损，完成第 1 轮真实立创落图、亲眼视觉自评与证据封存（未强行凑满 3 轮）。

## 1. 电路意图与电气拓扑（DEV-02 隔离 CAN 收发接口）

只读输入事实（未触碰任何 B 侧 / easyedatool / s2_r0 或历史校准答案）：
- circuit.json：E:/boardwise/.tmp_a_side/s2_r1/A/DEV-02/stages/01-intent/circuit.json
- presentation：E:/boardwise/.tmp_a_side/s2_r1/A/DEV-02/stages/presentation_p3_sp_pinGap.json（userLocks=[]）
- profiles：E:/boardwise/.tmp_a_side/s2_r1/A/DEV-02/stages/profiles.json
- 本轮提案基线：E:/boardwise/.tmp_aa_verify/lw1_compact_prop.json（railMode=pin-flags，副本存为 proposal_r1.json）

拓扑与 14 张网逐脚关系（partId 为提案内部 id；括号内为真机位号池分配的实际位号）：

| 提案 id（真机位号） | 器件/功能 | 关键连接 |
| --- | --- | --- |
| J1（J11） | 3P 端子（逻辑侧入口） | 1=CAN_TX→U1.3；2=CAN_RX→U1.2；3=GND1 |
| U1（U38） | NSI8121N1 数字隔离器 | 1=VDD1(3V3)、4=GND1；8=VDD2(5V_CAN)、5=GND2；3(INB)=CAN_TX、2(OUTA)=CAN_RX；6(OUTB)=CAN_TX_BUS→U2.1；7(INA)=CAN_RX_BUS←U2.4 |
| C1、C2（C54、C55） | 100nF 3V3/GND1 去耦 | 1=3V3、2=GND1 |
| U2（U39） | SIT1050T CAN 收发器 | 1(TXD)=CAN_TX_BUS、4(RXD)=CAN_RX_BUS；3(VCC)=5V_CAN、2(GND)=GND2；7(CANH)=CANH_PHY、6(CANL)=CANL_PHY；8(S)=STB_S→R2.1；5(Vref) 悬空 NC |
| C3、C4（C56、C57） | 100nF 5V_CAN/GND2 去耦 | 1=5V_CAN、2=GND2（U1.8 与 U2.3 同属 5V_CAN 网） |
| R2（R74） | 10kΩ 下拉 | 1=STB_S（接 U2.8 S 脚）、2=GND2 |
| L1（L9） | ACT45B 共模电感 | 1=CANH_PHY（U2.7）、2=CANL_PHY（U2.6）；4=CANH、3=CANL |
| R1（R73）+ JP1（JP5） | 120Ω 端接电阻 + 2P 跳线串联 | R1.1=CANH、R1.2=TERM_MID；JP1.1=TERM_MID、JP1.2=CANL |
| D1（D27）、D2（D26） | SMBJ24CA TVS | D1.1=CANH、D1.2=GND2；D2.1=CANL、D2.2=GND2 |
| J2（J12） | 3P 端子（总线侧出口） | 1=CANH、2=CANL、3=GND2 |

## 2. 紧凑座位设计思路与离线筛选经过

### 2.1 针对岳指出的三个病灶反向设计座位的原则
- 去耦贴电源脚：C1/C2 围绕 U1.1（VDD1，3V3）目标中心距供电脚尖端 35–55；C3/C4 围绕 U2.3（VCC，5V_CAN）目标 35–50，且不得进入 U1↔U2 的 CAN_TX_BUS / CAN_RX_BUS 信号走廊。
- 主链靠拢成对不交叉：J1 → U1 → U2 → L1 → J2 沿左到右阅读，相邻本体边距目标 35–65、IC 中心距目标 110–160；成对信号两端脚序上下顺序一致。
- 附属支路就近：R1/JP1 中心距 ≤60 使 TERM_MID 尽量一条短直线；D1/D2 靠近总线但横向间距 |xD1-xD2| ≥ 80（防 SMBJ24CA 型号字擦碰）；R2 贴近 U2.8（S 脚）。
- 全部坐标取 5 的倍数；电源/地只落旗标（S-16），内部信号默认不具名（ruling A，layout.labels=0）。

### 2.2 已核实的坐标/符号契约（profiles + agentadjusted 实测核对）
- 画布 y 向上，离线/活页图幅 (0,0,1170,825)，右下角标题栏 keep-out 为 (460,10,1160,190)（corner 3）。
- 脚位变换严格为 mirror_x ∘ CCW(θ)：rot=180, mirror=True 等价纯上下翻转 (x,-y)；rot=0, mirror=True 等价纯左右镜像 (-x,y)。因此 J1(rot=180,mirror=False) 配 U1(rot=0,mirror=False) 且 yJ1=yU1+5 时，CAN_TX / CAN_RX 两脚对两脚为纯水平直线（真机图左段已证实）。
- 进程内调用 agentadjusted.plan_agent_adjusted_layout 与 CLI draw plan --agent-proposal 的 layoutSha256 逐位一致（基线均为 5b41b635fa46…）。
- 自写相对框预筛 fast_free 与引擎 _al_part_conflicts 在 120 组随机多器件位姿上 120/120 判定一致。

### 2.3 离线未过闸候选的真实读数（未把未过规划闸的提案送上真机）
尝试收紧 U1–U2 并把 C3/C4 移到 U2.3 上方/外侧的候选，均返回 ok=False、reason=unroutable_net（部分伴随 adj>0 文字框冲突挪移）：

| 离线候选 | 参数要点 | 规划器实测结果 |
| --- | --- | --- |
| 种子基线 pin-flags | U1=(330,480,0,f)、U2=(540,485,180,t)、C3=(460,470,180,f)、C4=(460,510,180,f) | ok=True，rawSegSum=1525、maxPoly=215、detour-relaxed×2、adjN=2 |
| 种子 cluster-flags 半径 60 | 同上仅改 railMode | ok=False，unroutable_net |
| compact1 pin-flags | U1=(310,500)、U2=(470,505,180,t)、C3/C4=(440/490,565)、L1=(620,505) 等 | ok=False，CANL_PHY cannot connect seed pair: detour ratio exceeded (520,510)->(580,490)，adj=2（4.18s） |
| compact1 cluster-flags r=55 | 同上 | 42.07s 后 unroutable_net：CAN_RX_BUS detour ratio exceeded (365,505)->(430,515) |
| compact1 cluster-flags r=70 | 同上 | 42.69s 后 unroutable_net：CAN_RX_BUS 线段与异网 5V_CAN 线相交 |
| u2rot0_a pin-flags | U2=(475,495,0,f)、C3/C4 置于上方 | ok=False，CAN_RX_BUS detour ratio exceeded (360,505)->(410,480)（8.35s） |

失败根因（真机 PNG + 规划器 problems + agentadjusted.py 源码交叉验证）：
1. U2（SIT1050T）左侧引脚自上而下固定为 TXD(1)、GND(2)、VCC(3)、RXD(4)，10 单位等距，GND 与 VCC 物理上夹在 TXD/RXD 之间。
2. _al_place_flag_for_pin 的 _flow_rank 优先尝试 rotation=0 的旗流向（电源旗向上、地旗向下），VCC/GND 的竖直引出线与旗 glyph 在 TXD/RXD 之间形成竖栅栏。lw_r1 真机 layout 中可见 GND2 引出线 (515,480)→(505,480)→(505,465) 在 x=505 竖穿 y≈470（TXD 层）直连路径，5V_CAN 旗落在 (500,490) 挡住 y≈485 直连路径，迫使 CAN_TX_BUS 上绕 y=440、CAN_RX_BUS 下绕 y=525（两条 detour-relaxed）。
3. 若把 C3/C4 拉近到 U2.3 左侧 30–50 处，电容本体与固定在下方、向右伸出约 66 单位的型号字框（CL05B104KB54PNC）会侵入同一通道，触发 _al_part_conflicts 座位挪移或压缩通道至旗/线无处落脚，报 detour ratio exceeded。预算耗尽前未收敛出既紧凑零挪移又过闸的更优离线提案，故未把未验证提案写上活页。

## 3. 真机落图执行与纪律核验（Phase 1）

执行方式：外层 E:/boardwise/tools/swarm_task.py lock-run --repo E:/boardwise --name bridge-real --timeout-seconds 180 --command-timeout-seconds 600 内串行调用 E:/boardwise/.tmp_a_side/aa_verify/run_host_apply.py --case lw_r1（一次锁内完成 R1 身份核对、sch.doc.new 新建空白页、draw plan、draw apply 及脚本自带 edit plan --move 尝试）。

- 工程与页身份：R1 核对 test v4（projectUuid 1ea6af15c2b1bd8132b46a0648d4e149ced21066c4a6650bbffd40dc5e286a5b）与焦点工程名；由 sch.doc.new 自动新建空白测试页（原生渲染标题栏显示位于 Schematic11 下、图页 P7），落图前 emptyCheck 确认非图框器件数 nonSheetComponents=0 且活动页 UUID 等于新页 UUID。
- 推荐最佳页 pageUuid：ae7ceecca1a03fa4（case lw_r1，本轮唯一落图页）。
- draw plan 真机读数：rc=0、ok=true、outcome=planned、耗时 6.6s；route=agent-adjusted；agent_direct_plan 直译 41 根内部无名铜线与 19 面旗（不经 module_plan 千行改写/拒图）；layoutSha256=5b41b635fa46dcc2cdc2846f956d9372aa7676e45bc3bfeb5ddaeeb4e0cc5b25，与离线基线完全一致。
- draw apply 真机读数：rc=0、ok=true、outcome=applied、reason 为空、guardsProblems=[]、耗时 42.3s；persistence=saved_unverified（宿主已保存；关工程磁盘重载 + Protel2 逐脚终验按任务书分工由主代理执行）。
- live move 尝试：liveMoveOk=false（attemptCount=36，均为旗附着线点拒重画的预期拒绝），故页面保持 draw apply 落图原状，best_native.png（复制自 apply_render.png）即该页最终状态原生渲染。
- 禁地/参考页保护：未打开、移动、修改或删除 Schematic2（P10–P25）、Schematic3/4/6 参考页，也未碰 P1–P6 旧测试页。ref_sha_before.json 记录的 17 个受保护 .esch2 文件与交卷前磁盘实测 SHA-256 逐一比对，差异数 DIFF_COUNT=0（P10 SHA 亦匹配已知值）。
- 立创进程安全：全程只走在线 bridge daemon（127.0.0.1:61190）与 swarm_task.py lock-run；从未重启立创 GUI、从未拉起 lceda-pro.exe、从未 taskkill 立创、未做任何 CUA 点击/按键/菜单操作、未调用 sys.set_document_source / getDocumentSource。
- 硬闸/软项：hardViolations=[]（5 类电气/物理底线全过），内部信号具名 label 数=0；软告警 54 条（text-overlap 47、pin-text-press 1、text-on-wire 6）——视觉自审确认其中压字在真机渲染里真实可见，未被 soft 标签掩盖。

## 4. 几何紧凑度 / 线长 / 折角 / 旗角度实测

离线基线与真机 lw_r1 的 layoutSha256 相同，几何读数完全一致：

| 指标 | 读数 | 评价 |
| --- | --- | --- |
| 器件数 / 铜线段数 segments | 14 / 41 | 41 段内部铜线（T 接分段后） |
| 总线长 rawSegSum（各段折线长度和） | 1525 | 与种子参考线长 1525 相同 |
| 去重净铜长（按网共线合并区间） | 1445 | 参考值 |
| 最长单折线 maxPoly | 215 | <250，但含多段绕行 |
| 最长纯直线段 maxStraightRun | 130 | 最大直段 |
| 最大直线段总条数 nStraightRuns | 45 | 走线方向切换/分段偏多 |
| 折线内方向折角 polyBends（不含跨段拐点） | 18 | 配合大 U 环视觉明显 |
| ≤5 单位短腿 / ≤10 单位短腿 | 7 / 11 | 小短腿偏多 |
| 网络标签 labels | 0 | 符合 ruling A |
| 旗标数量与分布 | 19（3V3×3、5V_CAN×4、GND1×4、GND2×8） | GND2 旗 8 面偏多 |
| 旗角度分布 | 3V3@0×3；5V_CAN@0×3、5V_CAN@90×1；GND1@0×3、GND1@180×1；GND2@0×7、GND2@180×1 | 1 面 5V_CAN 旋转 90° 字竖排，2 面地旗旋转 180° |
| 去耦中心→供电脚尖端距离 | C1→U1.1 44.7、C2→U1.1 55.9、C3→U2.3 58.5、C4→U2.3 58.5 | C1 达标，其余略高于 50–55 |
| 主链中心距 | J1-U1 160.1、U1-U2 225.1、U2-L1 175.3、L1-J2 190.0 | U1-U2 过远（目标 110–160） |
| R1-JP1 中心距（TERM_MID） | 40.3 | ≤60 达标，TERM_MID 连线短 |
| D1/D2 横向间距 |xD1-xD2| / 中心距 | 20 / 121.7 | 横向间距 <80 未达标 |

## 5. 亲眼视觉自评（对照 best_native.png 原生渲染逐岛核对）

位号说明：宿主位号池已占用低位号，落图后分配为 J11/J12、U38/U39、C54/C55/C56/C57、L9、R73/R74、JP5、D26/D27；位号虽变，脚号与电气网络与提案一一对应（可自行按第 1 节表核对）。

1. 逻辑侧入口与数字侧去耦岛（J11、U38 左侧、C54/C55）：
   - 是什么/怎么接：J11 为左侧 3P 端子，其 2 脚与 1 脚分别经近乎水平的绿线直连 U38（NSI8121N1）左侧 OUTA(2) 与 INB(3)，对应网表 CAN_RX 与 CAN_TX；J11.3 旁有 GND1 旗，U38.4（GND1）下方有地旗。C54/C55（100nF）跨在 3V3 与 GND1 之间，位于 U38 左上方。
   - 画面问题：C54 附近 3V3 字样与电容/旗重叠，C54/C55 周边 3V3 旗文字与 100nF、位号字互相挤碰（对应 text-overlap 软项），不够干净。
2. 隔离跨岛信号（U38 右侧 ↔ U39）：
   - 是什么/怎么接：U38 右侧 VDD2(8) 接 5V_CAN 电源旗、GND2(5) 接地旗；中间 INA(7) 与 OUTB(6) 两根信号线连到 U39（SIT1050T）左侧 RXD(4) 与 TXD(1)，对应 CAN_RX_BUS 与 CAN_TX_BUS，未接反。
   - 画面问题（严重）：这两根信号线没有直连，而是一上一下绕成两个大 U 形回环，把 C56/C57 包在中间——正是岳批评的大回环加弯弯绕绕。U1–U2 中心距 225.1 偏大；C56/C57 挤在 U39 左上外侧，旁边 5V_CAN 旗旋转 90° 文字竖排并与线擦碰。
3. STB 下拉支路（U39.8 ↔ R74）：
   - U39 的 S(8) 脚向右短接 R74（10kΩ），R74 另一端接 GND2 地旗，对应 STB_S 下拉，走线短、方向清楚，可读。
4. 共模电感、端接与 TVS 输出岛（L9、R73/JP5、D26/D27、J12）：
   - U39 右侧 CANL(6)/CANH(7) 两根平行线向右连到 L9（ACT45B 共模电感）左侧 2/1 脚，右侧 3/4 脚出 CANL/CANH 到 J12 的 2/1 脚，J12.3 接 GND2 旗；U39.5（Vref）未接线（NC），符合网表。
   - R73（120Ω）与 JP5（跳线）就近放在总线旁，中点 TERM_MID 短接（中心距 40.3），一端挂 CANH、一端挂 CANL，串联端接关系可读。
   - D26/D27（SMBJ24CA TVS）分别跨接 CANL-GND2 与 CANH-GND2，但 D27 位置偏高、上方 GND2 旗引线拉得较长，D26 与 D27 横向只差 20 单位近乎上下叠放；L9→J12 的 CANL 支路有多余下绕折弯。

总体结论（诚实自评，不端假绿）：
- 轻量链 5 类硬闸全过（hardViolations=[]、labels=0），逐块拓扑与网表一致；最终电气真值仍待主代理做关工程磁盘重载 + 宿主 Protel2 逐脚核对确认。
- 美观与可读性未达到无大回环的 40–50 分目标：U1–U2 间两条大 U 回环、U1–U2 中心距 225、C1/C2 与 3V3 旗字压叠、D1/D2 横向未拉开（20<80）及 D27 高位长地线均为明确残余缺陷，如实披露。

## 6. 证据路径索引

worktree 跟踪文件（本批提交）：
- docs/verification/draw-lightweight-overnight/dev02/REPORT.md
- docs/verification/draw-lightweight-overnight/dev02/proposal_r1.json
- docs/verification/draw-lightweight-overnight/dev02/best_plan.json
- docs/verification/draw-lightweight-overnight/dev02/best_layout.json
- docs/verification/draw-lightweight-overnight/dev02/best_native.png
- docs/verification/draw-lightweight-overnight/dev02/r1_metrics.json
- docs/verification/draw-lightweight-overnight/dev02/phase1_receipt_r1.json

主仓本地原始目录（未跟踪，不进 git）：
- E:/boardwise/.tmp_a_side/lightweight_overnight/dev02/lw_r1/（含 plan.json、layout.json、plan_summary.json、apply_result.json、apply_render.png、phase1_receipt.json、ref_sha_before.json）

## 7. 下一步最小建议（供主代理终验与后续同责修订参考）

1. 主代理终验：对推荐页 pageUuid=ae7ceecca1a03fa4 做关工程磁盘重载与宿主 Protel2 逐脚对拍（重点核对 CAN_TX_BUS / CAN_RX_BUS 回环铜线连通无跨网短接、U2.5 Vref NC 正确）。
2. 消除 U1–U2 竖栅栏的下一轮座位方向：
   - 不要再把 C3/C4 放在 U1 与 U2 之间的水平走廊里。应把 C3/C4 放到 U2 本体正上方偏左的错位排（拉开横向文字框净距）或离开 yU2±5 两层的左上方/左下方口袋，配合适度 railClusterRadius（约 40–50）的 cluster-flags，让 5V_CAN 簇旗落在走廊上沿之上、GND2 地旗落在下沿之下，让出中间直通带。
   - 若 U1–U2 净脚距不足以绕开旗，保留脚尖端到脚尖端 ≥90–110 单位（中心距约 175–195）并在离线规划确认 detourRelaxed=0、short5 显著下降后再上真机。
   - C1/C2 横向净距拉开 ≥65 避开 66 宽型号框，消除座位挪移和 3V3 压字；D1/D2 横向拉开 ≥80（例如均挂在总线下方，pin2 地脚朝下直指 rotation=0 的 GND2 地旗），避免 D1 飞到总线上方高位挂远地旗。