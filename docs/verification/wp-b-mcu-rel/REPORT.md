# WP-B（wp-b-mcu-rel）空间关系量尺/选点修复验证报告

## 1. 结论摘要

- 本批只修改 1 个源码文件：`src/boardwise/engines/placement.py`；新建 1 个测试文件：`tests/test_068_wp_mcu_minimal.py`；新增本报告目录 `docs/verification/wp-b-mcu-rel/`。
- **未修改 `drawcompiler.py`**（最终 SHA-256 与基线逐字节相同），**未修改 `ic_periphery.py`**（实际位于 `src/boardwise/engines/grammar/ic_periphery.py`，不在本批白名单内），**未修改 `NEAR_LIMIT`（恒为 300.0）或任何 budget/grid/clearance/tolerance 阈值**，**未改 `drawcompiler.py:12970` 文案函数 `_pin_side_note`**。
- 因为未改 `drawcompiler.py`，SOP 的 P43 历史几何 replay 不受本批源码改动影响（未改 `PROVENANCE.md` 与 `test_618`，二者不在白名单）。

## 2. 真实归因证据链（scout 判断逐条核验）

### 2.1 scout「15s 下 ok=False, cand=0」的主因：15s 预算截断假象（推翻其作为「电路无解/最终关系失败」的解读）

- 输入：`CircuitSpec`、`profiles.json` 取自 `E:/boardwise/.tmp_opto_068d_1222/inputs/mcu/`，T0 presentation 取原文件 `E:/boardwise/evidence/068e/after/mcu/plain/presentation.json`，页框 `(0,0,1170,825)`（同 `E:/boardwise/evidence/068d1c/recheck.py:97`），探针断言 `boardwise.__file__` 在 `E:/boardwise/.tmp_wt/wp-b-mcu-rel/src` 下。
- 基线 15s 预算（`CompileBudget(page_box=PAGE, time_budget_s=15.0)`，与 scout `run_ladder.py` 完全一致）：`ok=False, cand=0, wall=15.001s, truncated=True`，终态 `failures[0].category='layout-unsat'`，detail 原文说明路由代价场在 13440 次堆弹出后因 15.00s 预算耗尽而提前停止（原文明确写着 "the input may well be drawable given more time"）。
- 基线默认预算（`CompileBudget(page_box=PAGE)`，其 `time_budget_s` 字段默认值为 `None`）：**同一输入 `ok=True, cand=1, wall=16.661s, truncated=False, failures=[]`**，候选 `hard=0`、26 个声明脚全部接线（`wired=26/26`）。
- 因此 scout 看到的 `presentation-poor×5 + layout-unsat×2` 在 `ok=True` 时**仍出现在 `result.rejected`**：它们是编译器在 6 个构造变体与拓扑搜索过程中**探索并否决的中间候选拒因记录**，不是最终编译失败的拒因。scout 的 `ok=False, cand=0` 是 15s 恰好在拓扑搜索/路由完成前（16.66s vs 15s）截断的假象。
- 这对应任务书④.1 的**情形丙（部分证实）**：scout 把 `result.rejected` 中的中间变体拒因与 15s 超时截断混读成了不可解证据。

### 2.2 scout「`left-of(C6)` 量到 `U1.15(GND)`」：误读文案函数（证实 Lead 纠偏）

- 实测拒因原文为 `the relation left-of(C6, U1) is not honoured by the shape of U1's own symbol — the pin the branch hangs off, U1.15 on net GND, sits at (320, 595)...`，来自 `drawcompiler.py:12960-12982` 的说明文案函数 `_pin_side_note`，它拿 `_token_on`/`sorted(shared)[0]` 取的脚点与 object origin 比较生成解释句。
- 真实量尺链是 `dc._relation_violations`（`drawcompiler.py:33404, 33445`）→ `_points_for_relation`（33475 委托 `placement.relation_points_between`）→ `relation_holds`（委托 `placement.relation_holds`）。对 `left-of`（`_ORDER_KINDS`），两端 origin 均非 None 时实际返回 `(subject_origin, object_origin)`（本次插桩实测 `left-of(C6,U1)` 38 次调用全部量的是 origin 对，局部距离 136.6–246.2），与 `U1.15` 无关。按任务书要求**不改 12970 文案函数**。

### 2.3 白名单内真实可复现的量尺选点缺陷（情形甲，已修复）

在排查 `presentation-poor` 中间变体拒因时定位到 `placement.relation_points_between`（摆放搜索 `pl.relation_points` 在 `placement.py` 2336/5646/6051 行调用，与编译闸 `dc._points_for_relation` 共用的**同一把尺**）：

- 对 `NEAR`（属于 `_PIN_KINDS`），旧代码在 `shared_net_order` 选定的共享网 `net_id` 上调用 `_pin_on_net`，而 `_pin_on_net` 只做 `for token in sorted(nets): if nets[token] == net_id: return pin_of(...)`——**按 token 字符串字典序取第一个脚**。
- 多脚电源/地网上一个核心器件常有多个脚（如电源网 `VCC_3V3` 上 `A1` 有 `16/29/32/48` 四个脚）。旧尺对 5 个去耦电容 `near(C1..C5, core)` 全部只量**同一个字典序首脚**（如 `U1.16`）。当某个去耦支路紧贴核心在同网上的**另一个**电源脚（距离仅 20），却因离字典序首脚 320（> `NEAR_LIMIT` 300）被判 `near` 不成立。
- 在基线 MCU 默认预算运行中实测到这类假阴性中间拒因：`near(C4, U1)` 实测距离上限 310、`near(C5, U1)` 实测距离达 320/360（拒绝原因原文 `measured (115, 585) and (435, 585)` 等），4 次 `near` 变体拒因叠加 `left-of(C6)` 导致 6 个构造变体全部被拒（`notes` 原文：`no candidate from the 6 constructive variant(s) (left-of(C6, U1)), so the topology search was run`），被迫进入高成本拓扑搜索。
- 反例的直接性：`near` 在**同一条共享网**上是纯距离阈值谓词（`math.hypot(ax-bx, ay-by) <= near_limit`）。在固定共享网内，若存在某一对引脚距离 ≤ `near_limit`，`near` 的物理语义即成立；旧实现却用字典序首脚代替最近脚对，造成「物理上已贴近共享脚却报不近」的假阴性。

### 2.4 修复规则（最小、通用、单事实源）

只改 `src/boardwise/engines/placement.py` 的 `relation_points_between` 的 `NEAR` 分支及新增私有助手 `_nearest_pin_pair_on_net`（hunk 见下）：

1. **共享网选择与优先级完全不变**：仍按 `shared_net_order`（信号网 > 其它非 gnd 网 > gnd 网，547S 合同）逐网尝试；若该网上无任一端点有可用 pin 点，照旧 `continue` 到下一条共享网（保留既有回退语义，绝不返回 `None` 跳过可量的 `near`）。
2. **只在 `NEAR` 内部改取脚对**：在选定 `net_id` 内收集双方所有 `pin_of` 非 None 的脚点，取**欧氏距离平方最小**的 `(subject_pin, object_pin)` 点对；距离平局时按 `(token_subject, token_object)` 字典序取最小，保证与输入 dict 插入顺序无关的确定性。
3. **其余 4 个 pin kind 不动**：`same-row`/`same-column`/`horizontal-tap`/`vertical-tap` 是对齐关系而非纯距离阈值，仍走原 `_pin_on_net` 首 token 规则，逐字节不变。
4. **摆放与验收仍同尺**：摆放搜索（`pl.relation_points` → `relation_points_between`）与编译闸（`dc._points_for_relation` → `relation_points_between` → `pl.relation_holds`/`dc._relation_holds`）返回同一对点、同一个距离判定；返回的非 None 点对同时用于说明文案里的坐标报告，不会「量的点对和报的点对不一致」。
5. **阈值不动**：`NEAR_LIMIT` 保持 `300.0`，`CompileBudget.near_limit` 保持 `300.0`，`relation_holds` 的 `math.hypot(ax - bx, ay - by) <= near_limit` 一行未改。

改动行区间（`git diff -U0` hunk 头）：
- `@@ -1899,2 +1899,6 @@ def relation_points_between(`
- `@@ -1926,0 +1931,8 @@ def relation_points_between(`
- `@@ -1970,0 +1983,39 @@ def relation_points_between(`

## 3. 先红后绿因果测试（`tests/test_068_wp_mcu_minimal.py`）

- 自包含纯内存构造，**不读 `evidence/`、`.tmp`、`tests/fixtures/`**。全部用通用非 MCU 特定 id（`A1`、`B2`）与非特定网名（`RAIL_Y`、`GND_N`、`SIG_X`）。
- 7 条测试覆盖：单尺最近点对（单元）、编译器 `_points_for_relation`+`_relation_violations` 与搜索 `pl.relation_points` 同点同判定（小电路编译闸集成）、平局确定性、N2 信号网优先负控、对齐 kind 首 token 不变、单脚网不变、N1 阈值负控。
- 命令（改前，`PYTHONPATH` 为 worktree `src`）：
  `E:/boardwise/.venv/Scripts/python.exe -X utf8 -B tools/swarm_task.py run-tests --repo E:/boardwise/.tmp_wt/wp-b-mcu-rel --timeout-seconds 600 --mode focused tests/test_068_wp_mcu_minimal.py`
- 改前原始汇总行：**`3 failed, 4 passed in 0.23s`**（非 ImportError，全为目标断言 `AssertionError`）。
- 改前失败原文摘录（完整原文备份在 gitignored 目录 `.tmp_wp_b/red_before.txt`）：

```text
================================== FAILURES ===================================
___________ test_near_multi_pin_measures_closest_pair_on_shared_net ___________

    def test_near_multi_pin_measures_closest_pair_on_shared_net():
        pts = _points_between(pl.PlacementRelation(pl.NEAR, "B2", "A1"), 20.0)
>       assert pts == ((320.0, 0.0), (300.0, 0.0))
E       assert ((320.0, 0.0), (0.0, 0.0)) == ((320.0, 0.0), (300.0, 0.0))
E         
E         At index 1 diff: (0.0, 0.0) != (300.0, 0.0)
E         Use -v to get more diff

tests\test_068_wp_mcu_minimal.py:134: AssertionError
_______ test_near_compiler_gate_and_placement_search_share_same_points ________

    def test_near_compiler_gate_and_placement_search_share_same_points():
        # cap_gap=20: B2.1 sits 20 from A1.2 (on RAIL_Y) but 320 from A1.1.
        pts_c = _compiler_points(20.0)
        pts_s = _search_points(20.0)
>       assert pts_c == ((320.0, 0.0), (300.0, 0.0))
E       assert ((320.0, 0.0), (0.0, 0.0)) == ((320.0, 0.0), (300.0, 0.0))
E         
E         At index 1 diff: (0.0, 0.0) != (300.0, 0.0)
E         Use -v to get more diff

tests\test_068_wp_mcu_minimal.py:143: AssertionError
___________________ test_near_threshold_negative_control_N1 ___________________

    def test_near_threshold_negative_control_N1():
        assert dc.NEAR_LIMIT == 300.0
        budget = dc.CompileBudget(page_box=(0.0, 0.0, 800.0, 600.0))
        assert budget.near_limit == 300.0
        # Closest pair on RAIL_Y is B2.1(660,0) to A1.2(300,0) -> 360 > 300.
        pts = _points_between(pl.PlacementRelation(pl.NEAR, "B2", "A1"), 360.0)
>       assert pts == ((660.0, 0.0), (300.0, 0.0))
E       assert ((660.0, 0.0), (0.0, 0.0)) == ((660.0, 0.0), (300.0, 0.0))
E         
E         At index 1 diff: (0.0, 0.0) != (300.0, 0.0)
E         Use -v to get more diff

tests\test_068_wp_mcu_minimal.py:216: AssertionError
```

- 改后同命令原始汇总行：**`7 passed in 0.34s`**（全部变异恢复后又复跑一次：**`7 passed in 0.36s`**）。

## 4. N1 / N2 负控设计

- **N1（`test_near_threshold_negative_control_N1`）**：断言 `dc.NEAR_LIMIT == 300.0` 与 `dc.CompileBudget(page_box=...).near_limit == 300.0`；构造最近脚对距离 360（`(660,0)` 到 `(300,0)`）> 300，断言 `relation_points_between` 返回真实最近点对 `((660.0, 0.0), (300.0, 0.0))`（绝不返回 `None` 逃闸），且 `pl.relation_holds`、`dc._relation_holds`、编译器 `_relation_violations`（长度 1）均判 `near` 失败、`relation_miss > 0`。
- **N2（`test_near_keeps_547s_signal_net_priority_N2`）**：构造同时共享信号网 `SIG_X`（脚距 120）与电源网 `RAIL_Y`（存在脚距 10 的点对），断言仍量 `SIG_X` 的点对 `((120.0, 0.0), (0.0, 0.0))`，证明没有跨网挑近脚来凑 `near`，547S 共享网语义不回退。

## 5. 变异自证（≥2，实际 4 组；全部经 `swarm_task.py run-tests`，备份字节 + try/finally 写回 + SHA-256 核对，未用 `git checkout`）

每次变异只替换对应源码字节、跑 `--mode focused tests/test_068_wp_mcu_minimal.py`，随后写回备份字节并核对 SHA-256：

- 恢复后 `placement.py` SHA-256：`060eafc1441d6c6cd697528ced40710830b19017700395ee35f06d99d947a9bc`（与改后修复版完全一致）。
- 恢复后 `drawcompiler.py` SHA-256：`ac1a9f78f03af73c0e79993d9580f799f0a6e77e2c79252d8f624915ca3bfd08`（与原始基线完全一致）。

### M1（恢复 SHA 核对=true）

- 结果汇总行：`3 failed, 4 passed in 0.43s`（exit=1）
- 变红测试：`test_near_multi_pin_measures_closest_pair_on_shared_net`、`test_near_compiler_gate_and_placement_search_share_same_points`、`test_near_threshold_negative_control_N1`
- 仍保持绿的测试（共 4 条）：`test_near_multi_pin_tie_break_is_deterministic`、`test_near_keeps_547s_signal_net_priority_N2`、`test_alignment_kinds_keep_first_token_reading`、`test_single_pin_per_shared_net_unchanged`

### M2a_near_limit_999（恢复 SHA 核对=true）

- 结果汇总行：`1 failed, 6 passed in 2.36s`（exit=1）
- 变红测试：`test_near_threshold_negative_control_N1`
- 仍保持绿的测试（共 6 条）：`test_near_multi_pin_measures_closest_pair_on_shared_net`、`test_near_compiler_gate_and_placement_search_share_same_points`、`test_near_multi_pin_tie_break_is_deterministic`、`test_near_keeps_547s_signal_net_priority_N2`、`test_alignment_kinds_keep_first_token_reading`、`test_single_pin_per_shared_net_unchanged`

### M2b_hypot_999（恢复 SHA 核对=true）

- 结果汇总行：`1 failed, 6 passed in 2.33s`（exit=1）
- 变红测试：`test_near_threshold_negative_control_N1`
- 仍保持绿的测试（共 6 条）：`test_near_multi_pin_measures_closest_pair_on_shared_net`、`test_near_compiler_gate_and_placement_search_share_same_points`、`test_near_multi_pin_tie_break_is_deterministic`、`test_near_keeps_547s_signal_net_priority_N2`、`test_alignment_kinds_keep_first_token_reading`、`test_single_pin_per_shared_net_unchanged`

### M2c_first_pair_fallback（恢复 SHA 核对=true）

- 结果汇总行：`3 failed, 4 passed in 0.45s`（exit=1）
- 变红测试：`test_near_multi_pin_measures_closest_pair_on_shared_net`、`test_near_compiler_gate_and_placement_search_share_same_points`、`test_near_threshold_negative_control_N1`
- 仍保持绿的测试（共 4 条）：`test_near_multi_pin_tie_break_is_deterministic`、`test_near_keeps_547s_signal_net_priority_N2`、`test_alignment_kinds_keep_first_token_reading`、`test_single_pin_per_shared_net_unchanged`


说明：
- M1 还原整个修复（字节恢复 `placement.py.orig`）：两条核心因果测试与 N1 变红，N2、平局确定性、对齐不变、单脚不变 4 条宽断言仍绿。
- M2a（作弊改 `drawcompiler.NEAR_LIMIT = 999.0`）与 M2b（作弊把 `relation_holds` 的 hypot 上限硬写为 999）均精准让 **N1 单独变红**，其余 6 条（含两条核心因果测试）全绿——证明放宽阈值凑过会被 N1 抓住，且不会误伤因果测试本身。
- M2c（选点回退到首个排序脚对而非最近脚对）：两条核心因果测试与 N1 变红，N2 等 4 条宽断言仍绿。

## 6. 真实 MCU 输入固定参数改前→改后对照（纯离线）

参数与 scout 完全一致：同一 `circuit.json`、`profiles.json`、T0 `presentation.json` 原文件、页框 `[0,0,1170,825]`、`NEAR_LIMIT=300.0`、`class_of` 读 circuit 自身网类。两组预算：`time_budget_s=15.0`（与 scout 相同固定预算）与 `CompileBudget` 默认（`time_budget_s=None`）。

| 预算 | 版本 | ok | cand | wall(s) | truncated | failures | rejected 分类计数 | hard | gram findings | 26 脚 wired | 脚组成员 missing |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| 15.0s | 改前 | False | 0 | 15.001 | True | 1 (layout-unsat 预算截断) | layout-unsat:2, presentation-poor:5 | —（无候选） | — | — | — |
| 15.0s | 改后 | **True** | **1** | **11.685** | **False** | **0** | layout-unsat:2, presentation-poor:5 | **0** | 1 | **26/26** | **0** |
| 默认(None) | 改前 | True | 1 | 16.661 | False | 0 | layout-unsat:2, presentation-poor:5 | 0 | 1 | 26/26 | 0 |
| 默认(None) | 改后 | **True** | **1** | **10.859** | **False** | **0** | layout-unsat:2, presentation-poor:5 | **0** | 1 | **26/26** | **0** |

连通与脚组口径补充说明（如实披露，不把口径差异写成「未接通」）：
- 可读性硬闸 `rd.check(..., grammar_checker=dc.check_grammar, page_box=PAGE)` 改后 `hard_violations = 0`，26 个网表声明脚全部在 `nl.wired_pins`（`wired=26/26`），网表成员对源网表的缺失成员数 `missing` 全为 0。
- `run_ladder.py` 的 `group_exact` 口径（要求 `set(nl.group_of(m)) == set(n.members)` 完全相等）在改前默认预算即为 5/26、改后也是 5/26（几何相同）：差值全部是 `extraN=1`（`group_of` 组里多 1 个元素、缺 0 个）。额外元素核对脚本输出：`total_missing_memberships= 0 extra_members_sample= ['U1.63', 'U1.64'] extra_count= 2 | power_symbols_on_plan= ['GND']`。
- 改后候选上全部 `near` 空间关系实测距离与成立情况（`dc._points_for_relation` + `dc._relation_holds` 在成品 plan 上复量，`near_limit=300.0`）：C1->U1: 60 (成立)；C2->U1: 120 (成立)；C3->U1: 180 (成立)；C4->U1: 240 (成立)；C5->U1: 290 (成立)；C6->U1: 60 (成立)；R1->U1: 115 (成立)；R2->U1: 295 (成立)（**8/8 全部成立**）。
- 改后 `rejected` 中仍有 `presentation-poor:5`（其中 `near` 类 4 条）与 `layout-unsat:2`：它们属于被否决的中间变体（如某些摆位下电容沿支路排远仍超 300 被拒——这正是 N1 要求保留的正常拦截；以及任务书④.1 提到的 `C1.2` 旗引线严格包络被拒）。**本批不扩项去改旗座 `C1.2`。**
- 剩余独立缺口（属后续波次，不在本批闭合范围）：
  1. 候选 `grammar_findings = 1`：`[grammar-obligation-missing] circuitSpec.nets[VCC_3V3]: power net 'VCC_3V3' is drawn without a power flag`——根因是输入题库 `profiles.json` 缺少对应电源旗符号 profile（scout ④ 也指出三题库缺 PWR-VCC_3V3/5V，属符号库/profile 缺口），本批禁改库/禁借旗故如实保留。
  2. `C1.2` 等电容 value 字框严格包住旗引线脚尖导致的部分变体 `layout-unsat`（`C1.2` 旗座/默认字框缺口）——按任务书明确排除，不在本批修改。
  3. `_pin_side_note`（`drawcompiler.py:12970`）失败说明文案在 order 关系上引用字典序首共享脚与 origin 比较，文案容易误导阅读者（本批按禁令未改文案函数）。

## 7. `run-tests` 全量命令与原始汇总行（禁直调 pytest，一次一个文件）

统一前缀：`E:/boardwise/.venv/Scripts/python.exe -X utf8 -B tools/swarm_task.py run-tests --repo E:/boardwise/.tmp_wt/wp-b-mcu-rel --timeout-seconds 600`

| 命令（--mode focused 后缀） | 原始汇总行 | 结果与归属 |
| --- | --- | --- |
| `--mode focused tests/test_068_wp_mcu_minimal.py`（改前） | `3 failed, 4 passed in 0.23s` | 先红（目标 3 条 AssertionError） |
| `--mode focused tests/test_068_wp_mcu_minimal.py`（改后/变异恢复后） | `7 passed in 0.34s` / `7 passed in 0.36s` | 全绿 |
| `--mode focused tests/test_owner_rules.py` | `16 passed in 9.65s` | 全绿（新测试文件不违反 owner 合同） |
| `--mode focused tests/test_547_shared_branch_nets.py` | `13 passed in 0.22s`（基线未改前另跑亦 `13 passed in 2.59s`） | 全绿（N2/547S 合同） |
| `--mode focused tests/test_098_ic_periphery.py` | `57 passed in 16.08s` | 全绿 |
| `--mode focused tests/test_548p143_net_member_relation.py` | `9 passed in 0.18s` | 全绿 |
| `--mode focused tests/test_548p107_signal_endpoints.py` | `4 passed in 0.14s` | 全绿 |
| `--mode focused tests/test_115_flyback_page.py` | `9 passed, 1 skipped in 0.21s` | 全绿（1 条既有 skip） |
| `--mode focused tests/test_201b_placement.py` | `45 passed in 51.23s` | 全绿（含 `pl.relation_points` 与 `dc._relation_holds` 一致性测试） |
| `--mode focused tests/test_543i_visible_labels.py`（改后） | `3 failed, 6 passed in 68.56s (0:01:08)` | **基线既有 3 红，非本批引入**（见下） |
| `--mode focused tests/test_543i_visible_labels.py`（临时换回 `placement.py.orig` 基线对照） | `3 failed, 6 passed in 66.80s (0:01:06)` | 基线同样 3 条同名测试失败 |
| `--mode focused tests/test_116_ordinal_consumption.py`（改后） | `1 failed, 12 passed in 36.32s` | **基线既有 1 红，非本批引入**（见下） |
| `--mode focused tests/test_116_ordinal_consumption.py`（临时换回 `placement.py.orig` 基线对照） | `1 failed, 12 passed in 35.45s` | 基线同样 1 条同名测试失败 |

基线既有红归属证据（临时换回 `placement.py.orig` 仅做基线测量，测量后立即写回修复版并核对 SHA-256 一致、复跑新测试 7 绿）：
- `tests/test_543i_visible_labels.py` 改后失败 3 条：`test_every_reversible_run_names_itself_on_its_own_carrier`、`test_the_native_downgrade_names_the_seat_not_the_reserved_box`、`test_p1e_sentence_and_row_seat_run_on_a_real_module_plan`；与 `placement.py.orig` 基线失败 3 条**逐字相同**。本批未改 `drawcompiler.py` 与标签/旗座逻辑。
- `tests/test_116_ordinal_consumption.py` 改后失败 1 条：`test_098_scene08_refusal_is_byte_identical_to_the_recorded_baseline`（历史 098 场景拒因字节基线比对），与 `placement.py.orig` 基线失败**完全相同**。本批未改 `drawcompiler.py`；未改动任何既有测试文件断言（白名单也不允许）。
- 变异测试每次调用命令均为 `... tools/swarm_task.py run-tests --repo E:/boardwise/.tmp_wt/wp-b-mcu-rel --timeout-seconds 600 --mode focused tests/test_068_wp_mcu_minimal.py`。

## 8. 纪律与风险

- 全程在 `E:/boardwise/.tmp_wt/wp-b-mcu-rel`（分支 `task/wp-b-mcu-rel`，基线 `1f093d9131719b3152fa00e00b2f16297926023f`）操作；未进入隔壁 `wp-b-cross` 目录；未写主仓任何文件（仅只读 `evidence/`、`.tmp_opto_068d_1222/inputs/`、`.tmp_pt_wp_b/`）。
- 未启动 bridge daemon、未连 61190、未碰真机；未 push / merge / rebase / tag；未删任何文件（`.tmp_wp_b/` 保留供 Lead 复核）；探针单进程串行，无后台残留进程。
- 未修改 `core/`、`contracts/`、既有测试、fixtures、阈值或共享台账文档。
- 剩余风险：`NEAR` 在多脚共享网上取最近脚对后，对「刻意要求贴近指定单一 pin（例如 service pin 指定的特定脚）」的语义仍由既有 service-pin 专用通道（`point_override` / 543B service 分支通道）负责——`_relation_violations` 的 `point_override` 分支（`drawcompiler.py:33408-33412`）在其之前覆盖关系，不受本改动干扰；`test_098`、`test_547`、`test_548p107`、`test_548p143`、`test_115`、`test_201b` 全绿佐证无回退。建议 Lead 合入前在本地 L2 复核并复跑 M1/M2 变异抽查。
