# flyback 语法正路 A/B/C 三项通用修复本地集成记录（未达成整页 ok=True，如实交接）

本记录只陈述本地 `main` 已合入并已验证的事实，**不声称 19 件整页自动绘制已经突破，也不声称原生三关通过**。全部工作纯离线；未向远端 `push`（`origin/main` 仍停在 `61cd8d48b413eac3f7e56720f83de0ff68d84a51`）。

## 1. 合入与验证范围
- 合入基线：`61cd8d4`（此前 wave 1 的 10 个本地提交已按岳批准推送到 `origin/main`）。
- 本地 merge commit：`6499f600d98efb2a328b0939b92a0f45c5182b17`（`--no-ff` 令牌合入 `task/wp-flyback-grammar`，分支含 A、B、C 共 9 笔任务提交，区间 `61cd8d4..4ef04f1`）。
- 任务分支净改动文件（全部落在机器白名单内，越界 0）：
  - `src/boardwise/engines/drawcompiler.py`
  - `src/boardwise/engines/placement.py`
  - `tests/test_wp_flyback_grammar.py`（新建自包含测试文件，纯内存通用 id，不读 `evidence/` 或 `.tmp`）
  - `docs/verification/wp-flyback-grammar/` 下 `REPORT.md`（A）、`REPORT_B.md`（B）、`REPORT_C.md`（C）三份子报告。
- 三个账本任务 `wp-flyback-grammar`、`wp-flag-seat-b`、`wp-text-clear` 均已 `mark-merged` 返回 `ok=true`（各自交卷时 `closeout` 均 `ok=true`、porcelain 为空）。
- 子任务 C 的 criterion 要求纯 V1 `ok=True, cand≥1`（G2），**实测未达成，Lead 未对该 criterion 做 verify、蜂群计划未 accept**（不拿部分进展冒充整页判据通过）。

## 2. 三个通用修复的内容（零阈值/净空放宽、零碰撞判据放宽）
1. **A：半步关系修复舍入死区**（`drawcompiler.py` `_repair_relation_origins` 与两处调用）
   - 真因：原 `placement._repair_delta` 对半步差 `delta=±2.5`（`grid=5`）做 `round(delta/grid)` 银行家舍入得 `0`，`snapped=(0,0)` 返回 `None`，对齐同列关系永不产生一格横移候选。
   - 改法：在 `drawcompiler` 提供整格单件微移修复，只接受「坏关系集合严格缩小且不打破原满足关系、本体框不重叠、绑定座位一致、未锁件」的移动；`_relation_holds` 与阈值未动。当摆放无关系违约时函数原样返回（无操作）。
2. **B：摆放层旗位走廊预留丢 rung**（`placement.py` 新增默认关闭字段 `protect_all_flag_rungs` 与 `_flag_ladder_room_term`，`drawcompiler.py` 仅在 `_topology_placement` 对纯整页语法页开启）
   - 真因：上游 `_flag_seats` 按 515A-⑥ 传全 rung 候选脚旗位预留（点的占位全为 `(0,0)`），下游 `_priced_seats` 按 `net_id` 去重只留第一个 rung（退化为字母序首成员），把 `C13.2` 等备选脚全部丢掉，使其在摆放阶段无旗走廊保护被外网脚点/文字围住。
   - 旧测试保护：`test_515a_draw_holes.py` 钉 `_topology_request.evaluate` 明细，故不改 `_priced_seats` 和默认分支；开关默认 `False`，仅纯非岛页整页语法路径开启。
   - 改法：同网全部 rung 预留框取并集，计外来本体面积、外来字框面积与外网脚点 `_burial_depth`（排除自身），**不豁免任何引线/框碰撞判据**。
3. **C：声明文字落座冲突避让**（`drawcompiler.py` `_reseat_declared_text_conflicts` 等，仅纯非岛页非 `native-attr` 路径启用）
   - 真因：`_part_texts` 声明锚点分支把 `_declared_rows` 无条件直写 `plan.texts`，不看 `walls`/`occupied`，导致 18 条 `text-overlap`（7 对字框互叠、11 处字框压他件本体）。
   - 改法：未冲突行保留原锚点；冲突行在自身声明对附近按确定性网格阶梯微移避开 `walls + 自身 _part_box + pin_rows + 逃逸带`，找不到合法位按合同拒绝（不删字、不藏字、不改常量数值）。
   - **真机落地注意（C 自报风险）**：C 在 `native-attr` 以外模式移动声明文字行，`drawapply.py` 在该模式下不会为移动行自动生成 `PlanAttributeMove`——若未来走此路径上真机，需先核 `draw plan`/`draw apply` 的文字落位一致性，不可默认离线字框已自动落到画布。

## 3. 变异与回归证据
- **Lead 亲手独立变异（均字节备份、`try/finally` 写回、SHA-256 一致校验、复跑绿，porcelain 全空）**：
  - A：`_repair_relation_origins` 函数体早退原样返回 → `1 failed, 3 passed`，精确红 `test_t_a_aligned_order_origins_repaired_and_one_ruler`，负控与 B/C 测保持绿，恢复后 `4 passed`。
  - B：`placement.py` 关闭 `protect_all_flag_rungs` 分支 → `2 failed, 2 passed`，精确红 `test_t_c_all_flag_rungs_are_protected_not_only_head` 与 `test_t_c_negative_control_flag_protection_monotonic_and_non_vacuous`，恢复后 `4 passed`。
  - C：将调用处 `reseat_declared` 置 `False` → `2 failed, 4 passed`，精确红 `test_t_d_conflicting_declared_rows_reseat_without_overlap` 与 `test_t_d_negative_control_no_hidden_text_and_honest_refusal`，恢复后 `6 passed`。（过程披露：Lead 第一次做 C 变异时误写中性表达式 `None or f()` 实际仍调用 `f()` 得 6 passed，发现后改成 `False` 重测拿到上述真实先红。）
- 回归读数（`run-tests --mode focused` 或 Lead 在主仓 `release_check.py focused` 实测）：
  - `tests/test_wp_flyback_grammar.py`：`6 passed`（合入主仓后 Lead 复测 `6 passed in 2.23s`）
  - `tests/test_053b_drawcompiler.py`：`98 passed, 2 skipped`（与基线逐字一致）
  - `tests/test_201b_placement.py`：`45 passed`
  - `tests/test_515a_draw_holes.py`：`22 passed`
  - `tests/test_owner_rules.py`：`16 passed`
  - `tests/test_547_shared_branch_nets.py`：`13 passed`
  - `tests/test_098_ic_periphery.py`：`57 passed`
  - `tests/test_548d_flag_corridor.py`：`23 passed`
  - Lead 补跑 C 未跑完的 3 个文件：`test_068m_default_rows.py` `4 passed`、`test_single_module_pin_text_gate.py` `5 passed`、`test_548p18_final_rail.py` `5 passed`（均 rc=0）。

## 4. SOP `548P126` 回放与本地哈希
- 合入 `main` 后运行 `evidence/548P126/replay/replay.py`（102.3s，因 P43 与 548P126 历史快照 `geometryEqual=false` 返回 `rc=1`，属既有 `not-replayable` 状态）：
  - WiFi：`ok=True, geometryEqual=True, layersIdentical=True, pinTipsIdentical=True, declaredFeet=18, problems=[]`。
  - P43：`ok=True, pinTipsIdentical=True, declaredFeet=20, problems=[]`，本次 `geometryReplay` = `440ff95d4fa6718535daf6deccef6fa6cc0c3a04f4a9198ec9b792bcc9156bfa`，与合入前备份 `result.json` **完全相同**（`currentReplayGeometrySha256` 未变，金页几何零漂移）。
- 本地 gitignored `PROVENANCE.md` JSON 块只同步 `drawcompiler`、`placement` 两个真实 `engineSha256`（文件事前备份在 `.tmp_dispatch_1223/prov_backup_pre_fg/`），`status` 保持 `not-replayable`，历史 `cases` 未动；`tests/test_618_p126_provenance.py` 测试文件未动。
- 复测：`test_620a_replay_engine_current.py` `2 passed`、`test_700q_statement_gap.py` `7 passed`、`test_700p_stub_lead.py` `9 passed`。

## 5. 合入 `main` 后纯 `flyback` 正路 V1 实测（Lead 无 spy 亲跑）
- 输入：`presentation` 仅含 `kind/specVersion/grammarRef='flyback'`（去掉 `islands/modules/mainPaths/sidePreferences`），电路与库为 V1 19 件 16 网，`CompileBudget(page_box=(0,0,1170,825), grid=5, time_budget_s=90.0)`。原始读数存跟踪 JSON `main_readings.json`（同目录）。
- 结果：`ok=False, candidateCount=0, wallSeconds=35.89, truncated=False`；`rejected` 共 7 条（`layout-unsat: 3`、`presentation-poor: 4`）：
  - 构造梯变体 4 条 `presentation-poor`（中间变体拒因：`left-of(R8,U4)`、`right-of(C10,U5)`、`near(C13,T1)`、`near(R15,R3)`）；
  - 构造梯变体 2 条 `layout-unsat`（`R8`、`R3` 的声明 reference/value 行在 4 rung 内无完全自由侧位）；
  - **`topology-search` 变体 1 条 `layout-unsat`（最接近成功的变体）**：已过关系、两轮旗、全导线布线和文字重叠闸，最后停在末端标签载体落座——
    原文摘要：`the label 'GATE' at (225, 525) has a conductor through its box that no seat on its own ladder clears: a LED_K run runs through [233, 520.5, 265, 529.5]`（标签框被 `LED_K` 走线穿过，梯子无完全自由座位）。
- 另一对照（Lead 在上游用 `userLocks` 锁定一组语法关系全满足 `nrel=0`、本体零重叠的紧凑坐标，`scope='module'`）：锁关系闸秒过（无冲突），进入布线后 82.4s 未截断，最终可读性检查只剩 **1 条 `text-on-wire`**（`T1.pinName[2]` 被 `SEC_GND` 线段穿过 10 单位）；而关系未清零的锁会被 0.07s 具名拒绝（`userLocks` 与语法冲突保护正常工作）。
- 结论：**非岛页 `flyback` 语法自动管线历史上未在 19 件整页端到端贯通，A→B→C 每闭合一层通用缺口就推进一层，当前最新剩余缺口集中在「导线布线后末端网络标签载体座位与既有导线的避让/预留一致性」（以及 `userLocks` 路径的脚号文字与导线避让）**。

## 6. L2 结果
- L2 轮次 `release-92b7935b46`：目标数 `27` 个测试文件（排除已证实基线红的 `test_115`/`test_120`），状态 `passed`，pytest 汇总 `569 passed, 3 skipped in 307.84s`，耗时 `308.65`s（`rc=0`）。
- 已知主仓基线红保持原样披露（非本批引入，未改其测试）：`test_115`/`test_116` 的 `098 scene 08` 哈希钉、`test_120` 两条 `shared_stem` 桩签名 TypeError、`test_543i` 3 条 `net DTR` 拒线、`test_618` 本地 `not-replayable` 3 条。未跑 L3。

## 7. 真机侧状态与未动清单
- 焦点工程 `/test v4` 已只读核实（`focused: true`、写授权通过、`draw preflight` 身份层一致）。
- 经官方桥动作 `sch.doc.new` 在 `/test v4` 新建了一张**空白测试页 `P19`（`pageUuid=e45623829027c36b`，`preflight ok=True`，真实页框 `[0,0,1170,825]`，keep-out `[460,10,1160,190]`）**；**该页未写入任何图元，也从未覆盖、修改或删除任何既有页**（`P18`=`2e2aa107ff1f4ba7`、`P1`=`4b4a637a79066b0d` 等全部未动）。按红线未确认不删页，`P19` 保留在工程中交岳处置。
- `boardwise` bridge daemon（会话内受管后台 job 以 `bridge start` 前台启动）按交卷前清理子进程纪律在交卷前停止并核对端口 61190 无监听（已实测端口 61190 监听为 0、运行中后台 job 为 0，用户立创 EDA 与正常浏览器进程未动）。
