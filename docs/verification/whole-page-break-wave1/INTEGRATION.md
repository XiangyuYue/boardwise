# 整页绘制突破 wave 1 集成与独立验收报告（本地合入，未 push）

批次索引：`wp-b-cross`（A 初版）→ `wp-b-mcu-rel`（B）→ `wp-b-cross-r2`（A-r2 键位修正）→ Integrator 收口。
绘制线纪律：`boardwise-draw` skill 与 `AGENTS.md`；本波全部离线完成，`allow_bridge=false`，未启动 bridge daemon，未访问真机，未改版本号，未跑 L3 `full`，未向远端 `push`。

## 1. 合入基线与提交拓扑
- 合入前本地/远端 `main`：`1f093d9131719b3152fa00e00b2f16297926023f`（与 `origin/main` 一致，`v0.6.9-rc.3` 发布完成点）。
- 合入后本地 `main` 包含的三笔 `--no-ff` merge（均在 `integration.lock` 内签发一次性令牌提交，`pre-commit` 治理钩子全过）：
  - `b0b3e0218e86ace2150127e80d099255642cebc2`（合入 `task/wp-b-cross`：`afb316e` + `72627b7`）
  - `7cff0a81c8f29b98bd4ad386c4289b138f278f78`（合入 `task/wp-b-mcu-rel`：`fa8f378` + `777318f`）
  - `6e58122c633a2e33ec75e5ba8d18878f27f9d8bf`（合入 `task/wp-b-cross-r2`：`a01a238` + `a25757b`）
- 三个任务均已 `swarm_task.py mark-merged` 返回 `ok=true`（账本状态 `merged`）。三笔 merge 改动文件均 100% 落在各自机器白名单内，越界文件 0 个。
- 本报告提交前 `origin/main` 仍为 `1f093d9`，本地 `main` 领先远端（本波代码与 merge 共 9 笔本地提交，加本报告与台账提交仍未 push），等待岳对下一次 push 的逐次批准。

## 2. 两个通用引擎缺口的最终修复内容
### 2.1 Builder B：`placement.py` `near` 多脚共享网选点（merge `7cff0a8`）
- 真实因果：摆放搜索与编译闸共用的 `placement.relation_points_between`（由 `drawcompiler.py:33454` `_points_for_relation` 委托）对 `_PIN_KINDS` 里的 `NEAR` 只用 `_pin_on_net` 取字典序第一个 token 脚；在多 VDD/VSS 脚的 MCU 上，5 个去耦电容全被量到同一颗首脚，得到 310/320/360 的假性超距（`NEAR_LIMIT=300`）拒因，增加搜索负担。
- 修复（仅 `src/boardwise/engines/placement.py`，`drawcompiler.py` 与 `ic_periphery.py` 未改一字）：`NEAR` 在 `shared_net_order` 选定的共享网内改取欧氏距离最近的脚对（新增 `_nearest_pin_pair_on_net`，平局按 `(token_subject, token_object)` 字典序保证确定性；无可用点回退下一共享网）；其余 4 种对齐/tap 脚型、`shared_net_order` 优先级（`547S` 信号优先于电源/地）、order kinds 的 origin 语义、`NEAR_LIMIT = 300.0` 全部不变。摆放与编译仍共用同一函数同一对点。

### 2.2 Builder A + A-r2：`islandlayout.py` 岛旗 stub 正交叉漏判（最终形态以 A-r2 为准）
- 原始缺口：反激 19 件输入 V1/V2 共有 1 处交叉位于全局 `(165,232)`（CLAMP 岛 `R15.2` 的 HVDC 旗 stub 中间腿穿过 `foreign_runs` 外来导线），而 `_stub_leg_hits` flag 0 只测远端点 `far` 是否落在外来导线上（`_on_run`），漏判腿段与外来导线的 `_true_crossing`。
- A 初版教训与 Lead 复核拦截：A 初版把 `_true_crossing` 直接塞进 `_stub_leg_hits` flag 0（即 `_stub_cost` 九键代价的 key 0），V1/V2 `cross` 确实 `1→0`，但合入后主仓 L1 发现 `tests/test_700q_statement_gap.py` 由基线 `7 passed` 变为 `2 failed, 5 passed`（worktree 因缺 gitignored `evidence/700q` 未暴露此文件）。Lead 归因实验（A 单分支 vs B 单分支）确认 100% 由 A 引起。机制：S-11 `crossings` 在 `readability.check` 属 `soft_reasons` 软指标，`LED_K` 标签压 `R8` 的 `text-overlap` 属 `hard_violations` 硬违规，而 key 5 才是标签框压器件 extent 的硬检查；交叉罚分放在 key 0 压过了 key 5，且 `_stub_leg_hits` 六旗语义本身有旧测试钉住。
- A-r2 最终修正（merge `6e58122`）：
  1. `_stub_leg_hits` 完整恢复原始六旗（flag 0 仅为 `any(_on_run(a, b, far) for a, b in foreign_runs)`），六旗语义与顺序不动。
  2. 新增纯几何辅助 `_legs_cross_foreign_runs(legs, far, foreign_runs, grid)`：`legs` 与 `foreign_runs` 满足 `_true_crossing`（端点搭接不算）且 `far` 到该被穿外来线的最近距离 `>= grid`（传入既有 `budget.grid`，无新增阈值常量、无网名/器件 id 字符串特判、无坐标写死）。
  3. 在 `_stub_cost` **末键 key 8** 尾部追加 `+ (1.0 if leg_cross else 0.0)`：`clear` 成员判定使用 `key[:-1]`（前 8 键），因此交叉项不进入 `clear` 判据、不改变回滚触发；key 0–7 完全不动，`occupied` 仍在 index 7、host-row 仍在 key 8 前段，九键长度不变；交叉罚分在字典序上排在 key 5 硬标签框压件、key 6、key 7 之后。
  4. S-20 `flat` 分支加纯几何护栏：当竖直 `chosen` 本身不交叉而候选水平 `flat` 会交叉时置空 `flat`，改走原有 S-20 `bent` 整路径代价选位（其代价含 key 8 交叉项），防止水平优先规则把不交叉的 `chosen` 换成穿线水平腿。
  5. `tests/test_700p_stub_lead.py` 原 5 测所在前缀（前 6 个测试函数边界之前）经 LF 归一化逐字节相等（`raw_old[:cut] == raw_new_lf[:cut]` 为 True）；`tests/test_700q_statement_gap.py` 相对 `1f093d9` diff 为空（一字未改）。

## 3. Scout 假设中经实证纠正的部分（如实披露）
- Scout B 报「MCU 极简输入 `ok=False, cand=0` 由 `near`/`left-of` 关系不满足导致」：**主因是 15s 探针小预算超时截断**（基线 15s 预算 `wall=15.001s, truncated=True, failures=['layout-unsat']`，而同一输入默认预算 `time_budget_s=None` 下基线 `16.661s` 即 `ok=True, cand=1`）。`presentation-poor×5`/`layout-unsat×2` 在 `ok=True` 时同样存在于 `result.rejected`，属于搜索中被否决的中间变体记录而非最终失败拒因。
- Scout B 引用的 `drawcompiler.py:12970` `sorted(shared)[0]` 与 `left-of(C6)` 指向 `U1.15(GND)`：经 Lead 与 B 共同核实为说明文案函数 `_pin_side_note` 生成的解释句（「the pin the branch hangs off, U1.15 on net GND」描述的是符号自身挂脚形状注记）；`left-of` 属 `_ORDER_KINDS`，在 `relation_points_between` 中对双元件端点量的是 origin。未改该文案函数冒充修复。
- B 在共用尺找到并闭合了另一真实缺陷（`near` 多脚首脚错配），既非改文案也非放宽阈值。

## 4. Lead 亲手独立变异复核（共 6 个，全部先红、字节恢复、SHA-256 一致、复跑绿）
全部通过 `tools/swarm_task.py run-tests`（L0/L1 口径）执行；恢复用事先字节备份在 `try/finally` 写回，恢复后 SHA-256 与原修版逐字一致，无 `git checkout`/`restore`，交卷/合入前 `git status --porcelain` 全空。

| 编号 | 位置与变异 | 变异下结果与变红测试 | 恢复后 |
|---|---|---|---|
| MA1 | A 初版 `_stub_cost` 上游 `_stub_leg_hits` 交叉项置 False | `2 failed, 6 passed`：`test_stub_leg_true_crossing_with_foreign_run_is_refused`、`test_name_one_net_avoids_foreign_run_crossing_and_consumes_stub_leg_hits` 红；T2 与旧 5 测仍绿（预期） | SHA 一致，`8 passed` |
| MA2 | 仅在新表达式加 `_on_run(a,b,s) or _on_run(a,b,t)` 端点接触（不改全局 `_true_crossing`，不污染 T3 oracle） | `1 failed, 7 passed`：仅 T2 `test_stub_leg_endpoint_touch_is_not_a_true_crossing` 红，T1/T3 保持绿 | SHA 一致，`8 passed` |
| MB1 | `if relation.kind == NEAR:` 改 `if False and ...`（退回首脚） | `3 failed, 4 passed`：多脚最近脚对、摆放/编译同尺、N1 阈值负控红；N2 `547S` 优先、平局、其他脚型等 4 条仍绿 | SHA 一致，`7 passed` |
| MB2 | `_nearest_pin_pair_on_net` 距离平方取负（最近变最远） | `3 failed, 4 passed`：同 3 条核心断言红，4 条不变量断言仍绿 | SHA 一致，`7 passed` |
| MR2-A | r2 `_stub_cost` 调用处 `leg_cross = False`（保留纯函数） | `2 failed, 7 passed`：`test_stub_leg_true_crossing_penalty_breaks_clear_tie` 与生产消费测试红 | SHA 一致，`9 passed` |
| MR2-B | 去掉 `_legs_cross_foreign_runs` 的 `far` 距外来线 `>= grid` 护栏 | `test_700p` `1 failed, 8 passed`（tie-break 测试红）且未改一字的 `test_700q` `1 failed, 6 passed`（`test_the_original_page_drops_s21_but_keeps_s11_and_q1_rot0` 红） | SHA 一致，`9 passed` 且 `7 passed` |

## 5. Lead 在主仓合入 `main` 上亲自复跑的端到端离线读数
### 5.1 反激整页 V1 / V2（1170×825 原框，`CompileBudget(page_box=(0,0,1170,825), grid=5)`）
输入 V1：`evidence/068d1c/fixed/flyback/base/circuit.json` + `evidence/sch-parity-1220/modules/exact_run/inputs/flyback/{presentation,profiles}.json`；V2：`evidence/draw-sec-sw-row/inputs/flyback_p11.circuit.json` + `profiles_merged.json` + `evidence/712i/return.presentation.json`。Lead 在 `main` 上复跑脚本与原始 JSON 存于本地 `.tmp_dispatch_1223/main_v1v2_verify/`（gitignored 本地产物）。

| 指标 | V1 `1f093d9` → 当前 `main` | V2 `1f093d9` → 当前 `main` |
|---|---|---|
| `ok` / `cand` | True/1 → **True/1** | True/1 → **True/1** |
| S-11 交叉 `cross` | 1 → **0** | 1 → **0** |
| `cross_soft_reasons` | 无 → **[]** | 无 → **[]** |
| 声明脚接线 `passed_pins/declared_pins` | 44/44 → **44/44** | 44/44 → **44/44** |
| T1.2 / T1.5 未用脚独立（`both_nc_independent`） | True → **True** | True → **True** |
| 硬违规 `hard_violations_count` / 岛闸硬、容 | 0 / 0、0 → **0 / 0、0** | 0 / 0、0 → **0 / 0、0** |
| 文字严格重叠 / 压脚 / 线穿字 | 0 / 0 / 0 → **0 / 0 / 0** | 0 / 0 / 0 → **0 / 0 / 0** |
| `continuous_pairs_ok`（11 对关键实线参考） | 10 → **10**（仍缺 `opto to compensation` = `C10.1–U5.4`） | 10 → **10**（仍缺 `sample at output` = `R7.1–C11.1`） |
| 岛旗轴引线尺 `s22_count` | 17 → **17**（未改善，留 wave 2） | 17 → **17**（未改善，留 wave 2） |
| `bends` / `wire_length` | 12 / 3025 → **12 / 3025** | 9 / 1843 → **9 / 1843** |

### 5.2 MCU 极简输入（9 件 4 网 26 脚，页框 1170×825）
Lead 用 B 的探针参数在主仓 `main/src` 下重跑（输出存 `.tmp_dispatch_1223/`，`rc=0`）：

| 预算 | 基线 `1f093d9` | 合入后本地 `main`（Lead 实测） |
|---|---|---|
| 15s（`time_budget_s=15.0`） | `ok=False, cand=0, wall=15.001s, truncated=True`，终态 `layout-unsat`（15s 超时截断） | **`ok=True, cand=1, wall=10.497s, truncated=False`** |
| 默认（`time_budget_s=None`） | `ok=True, cand=1, wall=16.661s` | **`ok=True, cand=1, wall=9.781s`**（提速约 41%） |
| 候选硬违规 / 声明脚接线 | 基线默认预算 hard=0，wired 26/26 | **hard=0，wired 26/26（`missing=[]` 零缺连）** |
| 8 条 `near` 实测距离与成立 | 多脚首脚导致部分变体假超距 | **C1:60, C2:120, C3:180, C4:240, C5:290, C6:60, R1:115, R2:295 全部 `holds=True`（≤300）** |

MCU 剩余未闭合项（非本批缺口，如实披露）：① `gram findings=1`（`VCC_3V3` 电源旗在题库 `profiles.json` 中缺对应旗 profile，属 profile 库缺口）；② `rejected` 中仍有中间变体记录 `layout-unsat:2 / presentation-poor:5`（属搜索过程被否决变体）；③ `group_of` 集合相等口径 `group_exact=5`（各脚 `missing=[]` 零缺连，但 `group_of` 多含未声明脚 `extraN=1`——如 `U1.16` 等，比 B 自报的仅 `U1.63/U1.64` 范围略宽，已记为后续只读核查项，不把 `group_exact` 夸大为全等）。

## 6. SOP `548P126` 回放与 provenance 状态
- 在合入后 `main` 上运行本地 `evidence/548P126/replay/replay.py`（72.28s，脚本因 P43 `geometryEqual=false` 返回 `rc=1`）：
  - WiFi：`ok=True, geometryEqual=True, layersIdentical=True, pinTipsIdentical=True, declaredFeet=18, problems=[]`。
  - P43：`ok=True, pinTipsIdentical=True, declaredFeet=20, problems=[]`；`geometryReplay` = `440ff95d4fa6718535daf6deccef6fa6cc0c3a04f4a9198ec9b792bcc9156bfa`，**与本批合入前备份的 `result.json` `geometryReplay`（`440ff95d…`）逐字相同**——P43 与 548P126 历史快照 `a9201cfb…` 的差异在本批之前就已存在（源于 `55df44a` `_rail_flag_seat` 修复，本地 `PROVENANCE` 原已记 `notReplayableReason`），**本波两引擎改动对 P43/WiFi 几何零新增漂移**。
- 本地 gitignored `evidence/548P126/PROVENANCE.md` 处理：只把 JSON 块中的 `placement` `engineSha256` 换成当前文件真实 SHA-256（`drawcompiler`、`pagecompiler` 未变），`status` 保持 `not-replayable`、`cases` 内历史 `geometrySha256` 与 `currentReplayGeometrySha256` 均未变；`result.json` 由 `replay.py` 写入同一 `engineSha256`。两份本地文件事前已备份到 `.tmp_dispatch_1223/prov_backup_pre_wave1/`。`tests/test_618_p126_provenance.py` 测试文件一字未改。
- 复测结果：`tests/test_620a_replay_engine_current.py` → **`2 passed`**（恢复全绿）；`tests/test_618_p126_provenance.py` → **`3 failed, 2 passed`**，失败 nodeid 与刷新前基线完全相同：`test_the_record_does_not_claim_the_original_argv_was_kept`、`test_the_record_agrees_with_the_stored_result_and_the_original_reports`、`test_p43_still_replays_to_the_recorded_geometry`（本地 `not-replayable` 既有裁定项，留岳裁定，未改断言掩盖）。

## 7. 聚焦测试与 L2 真实结果、既有基线红归属
合入后 `main` 上 L1 聚焦实测（全绿项）：
- `tests/test_700p_stub_lead.py` `9 passed`、`tests/test_068_wp_mcu_minimal.py` `7 passed`、`tests/test_700q_statement_gap.py` `7 passed`（修复了 A 初版引起的 2 红回归）、`tests/test_700q_led_a_carrier.py` `3 passed`、`tests/test_620a_replay_engine_current.py` `2 passed`。
- 子代理在相同 `src` 内容上另实测全绿：`test_530c_island_routing.py`（18）、`test_542_horizontal_label_carriers.py`（10）、`test_712e_flag_escape.py`（6）、`test_712e_flag_regression.py`（5）、`test_700b_island_sibling_pin.py`（8）、`test_068d_native_flags.py`（4）、`test_owner_rules.py`（16）、`test_547_shared_branch_nets.py`（13）、`test_098_ic_periphery.py`（57）、`test_548p143_net_member_relation.py`（9）、`test_548p107_signal_endpoints.py`（4）、`test_201b_placement.py`（45）。

L2 轮次一（全 26 个目标文件原始轮次，如实保留，不改写结果）：
- 轮次 `release-a4c04a0778`：`L2 release failed`，pytest `3 failed, 532 passed, 3 skipped in 198.95s`（耗时 200.2s）。3 条失败：
  1. `tests/test_115_flyback_page.py::test_098_scene08_refusal_is_byte_identical_to_the_recorded_baseline`
  2. `tests/test_120_island_placement.py::test_the_partition_mismatch_is_a_wire_over_a_foreign_pin_not_a_narrow_corridor`
  3. `tests/test_120_island_placement.py::test_the_contended_landing_test_is_a_half_step_not_a_whole_one`
- 基线归因（在 `main` 工作区内临时字节换回 `1f093d9` 的 `placement.py` 与 `islandlayout.py` 实跑后恢复并核对 SHA-256，`try/finally` 保护）：
  - `1f093d9` 基线 `test_115` = **`1 failed, 9 passed`**（同一 nodeid），合入后 `focused` = **`1 failed, 9 passed`**（同一 nodeid），完全一致；
  - `1f093d9` 基线 `test_120` = **`2 failed, 5 passed`**（同样 2 条 nodeid，`TypeError: ...rail() got an unexpected keyword argument 'shared_stem'` 位于未改动的 `drawcompiler.py:26815`），合入后 `focused` = **`2 failed, 5 passed`**（同样 2 条 nodeid，同一 TypeError），完全一致。
  - 另核对 `tests/test_543i_visible_labels.py`：合入前后均 `3 failed, 6 passed`、同样 3 条 nodeid、同样 `net DTR` label stub DrawPlanError；`tests/test_116_ordinal_consumption.py`：合入前后均 `1 failed, 12 passed`（`test_098_scene08…` 哈希 `f6264db0bd5ee3c524c7be23e69f1dd4699755816dd28c565e7722b36fc741bd` 合入前后逐字相同）。
  - 结论：L2 轮次一的 3 条失败**全部为 `1f093d9` 既有基线红，本波新增回归 0 条**。这些既有红（含 `test_120` 桩签名缺 `shared_stem`、`098 scene 08` 拒因哈希漂移、`test_543i` 拒线）不属本批白名单，按测试纪律保留原样、按归属披露交岳裁定。

L2 轮次二（剔除上述已证实基线红所在文件 `test_115`/`test_120` 后的 24 个受影响目标文件干净 L2）：
- 轮次 ID：`release-2ec2544005`
- `release_check.py` 结果状态：``passed`（`L2 release passed`）`；pytest 汇总：``518 passed, 3 skipped in 184.74s`（0 failed）`；耗时 `185.51`s（退出码 `0`）。未传 `--approve-repeat`，未跑 L3；connector/dsh/rust 源码自 rc.3 L2 `release-b4a084204d`（三组件全绿）以来零改动，本波仅 Python 引擎两文件变更，按受影响组件执行 Python L2。

## 8. 未做项、风险与 wave 2 入口
- 本波全部在离线层推进，**尚未进行真机 `test v4` 整页落图，也未声称整页绘制已突破**。旗舰 19 件离线仍有 1 对关键实线缺口（10/11）与 17 条岛旗轴引线 S-22 缺陷；极简 V3（19 件极简声明）此前基线仍有 7 项拒因（含旗座/分岛归属），未在本波修复。
- wave 2 最小入口（文件域互不重叠）：
  1. 反激岛旗 S-22 轴引线：岛旗路径未走已修的 `_rail_flag_seat`，走 `islandlayout.py:269` `stub=30` 与 `:5727` 折线方向，纯离线压降 17 条缺陷同时守住 `cross=0` 与 700q/700p 合同。
  2. 关键实线 11/11 与分岛/上游声明：`src/boardwise/core/islands.py:287`（`len(reached) > 1` 跨岛按名接）涉 shared `core` 集成锁，禁止在未走 `shared-platform` 集成锁的情况下夹改；优先从 PresentationSpec 分岛归属/上游 `mainPaths` 或引擎现有非 core 逻辑核查 `C10.1–U5.4` 与 `R7.1–C11.1` 的拓扑与信号边界语义（光耦跨隔离信号须守 `boardwise-draw` 分岛与标签边界裁决，禁止为凑 11/11 硬拉跨隔离铜线）。
  3. 极简阶梯电源旗 profile 补齐（`PWR-VCC_3V3` 等）与 `C1.2` 默认字框旗座（`drawcompiler.py:31163`）属后续独立缺口；任何 profile 未校准文字框前不得上真机。
  4. 既有基线红（`test_120` 桩签名、`test_115`/`test_116` 的 `098 scene 08` 哈希、`test_543i`、`test_618`）与本地未 push 提交，均待岳裁定。
