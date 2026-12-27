# LW7-B-FIX — 成员脚硬拒恢复 + 裸 move 非组旗放行回退 + flyback 硬冲突有界重试

## 0. 批次元信息
- Worktree：`E:/boardwise/.tmp_wt/lw7_b_fix`；分支：`task/lw7-b-fix`
- 基线 `base_sha`：`3fcb0a57fdcbe8a3b4f5474d9d287f97c58fcf24`（含 LW7-TEST-FIX 合并）
- 权限：`allow_bridge=false`、`allow_levels=["L0"]`。全程纯离线（`BOARDWISE_NO_AUTO_DAEMON=1`），未触碰 bridge/daemon/立创 GUI；测试只经 `E:/boardwise/tools/swarm_task.py run-tests --repo E:/boardwise/.tmp_wt/lw7_b_fix --mode quick <文件>`。
- 改动文件（白名单内）：`src/boardwise/engines/drawcompiler.py`、`src/boardwise/engines/moveblock.py`、`tests/test_037_moveblock.py`、`docs/draw.md`、本报告。`src/boardwise/cli.py` 只读核对后**未修改**（其零候选出口已完整，见 §1）。
- 未修改任何禁止文件：`tests/test_054_draw_cli.py`、`tests/test_068p_flyback_retry.py`、`agentadjusted.py`、`pagecompiler.py`、`drawapply.py`、`readability.py` 等一行未动。

## 1. 任务 1：不存在/丢失的电路声明成员脚恢复硬拒（必做，已完成）

### 根因
1. 入口层缺少「成员脚在符号 profile 引脚表中存在」的事实校验：`_compile_once` 第 3 步 `_library_failures` 只检查每个 part 有无非空 `SymbolProfile`，不检查 `circuit.nets[].members` 里的具体 `REF.PIN` token。`R2.9`（`R0402` 只有 pin 1/2）因此顺利通过入口。
2. 终闸层 `readability._netlist_partition`（`readability.py` 第 1124 行 `domain = {pin for pin in net.pin_points if pin not in nc_pins}`）只遍历图上存在的 `net.pin_points`：被丢掉的 `R2.9` 不在 `domain` 里，`netlist-partition-mismatch` 自然沉默；`TAP` 网其余脚照常画出候选，`result.ok=True`、`rc=0`。
3. `KIND_REQUIRED_PIN_NOT_CONNECTED` 在 LW6-COMP2 中已从 `GATE_REFUSAL_KINDS` / `_gate_failure` 的 `facts-missing` 分支移除，且不在 5 硬 kind 集合内，兜不住被静默省略的成员。

### 修法（纯电气成员事实，不加任何文字/间距规则，不扩 `GATE_HARD_KINDS` 集合）
- 在 `drawcompiler.py` 新增 `_canonical_member_pad` / `_canonical_nc_keys`：复用引擎既有 `_pin_of_token`（先 number 后 name 的唯一尺，与 `grammar.base.profile_pin_for` / `readability._canonical_pin` 一致，保证 `D1.A` 这类按名书写合法 pin 不误杀），把非 NC 成员与 `circuit.nc` 统一折算到 profile pin number 键。
- 新增 `_member_pin_failures(circuit_spec, book, spec_path)` 并挂入 `_compile_once` 第 3 步 `_library_failures` 之后：`circuit.nets` 中任一非 NC 成员 `REF.PIN` 在符号 profile 引脚表中解析不到 → 立即返回 `GrammarFailure(category=FAILURE_FACTS_MISSING, subject=<REF.PIN>, detail=<点名具体脚与符号 pin 表缺失>)`，`result.candidates == []`、`result.ok=False`。
- 新增 `_member_partition_gate_violations(plan, circuit_spec, book)`：用已导入的 `derive_netlist(plan, book)` 检查已放置件（`plan.parts`）的每个非 NC 声明成员 canonical pin key 是否出现在 `nl.pin_points`（未放置件按 538A scope 规则不越界判缺）。若缺失，生成 `KIND_NETLIST_PARTITION` `HardViolation` 并入 `_try_island_variants` 与 `_build_one_variant` 的现有 `island_gate_violations` / `single_module_gate_violations` 输入——走既有 5 硬 kind 拒图通道，`GATE_HARD_KINDS` 仍为原 5 类，不恢复 `KIND_REQUIRED_PIN_NOT_CONNECTED` 的全局硬拒，不误伤其它轻量容忍用例。
- `cli.py` 无需改动：`_cmd_draw_compile` 既有 `not result.ok` 分支已正确输出 `0 candidate(s), N failure(s)`、写 `ok=False`/`candidates=[]`/`recovery`（`route=agent-adjusted`、`automaticCandidates=0`、`reuseEmptyPage=True`、`command='boardwise edit plan --move'`、规定 `forbidden` 列表与含 `no legal candidate`/`ask the user` 的 `reason`）并打印 `_draw_zero_candidate_next_line`（`next: no automatic candidate ... agent-adjusted ... reuse an existing empty page`）后 `return 5`。引擎恢复硬拒后两个原 `test_054` 测试不改一行自然转绿。

## 2. 任务 2：回退裸 `--move` 非组 netflag 放行、保留 `.runs` 修复（必做，已完成）

### 回退 / 保留矩阵（对照 `c6d8b1fc` 原版与当前 HEAD）

| 代码面 | LW7-MOVE-NETFLAG 原改动 | 本批处理 | 结果 |
| --- | --- | --- | --- |
| `plan_wires` 无 `attachment_ops` 裸路径线上的 `netflag` | 从 `attached` 拒图里滤掉 `netflag`，收集 `stationary_flag_anchors` 走 `_route_via_flags` 重画 | **回退**为 pre-LW7 `attached` 全量收集与原文 `MoveRefused`（`non-group attachment` … `label / netflag / 认不出的图元 v1 一律拒绝`） | 裸 `--move` 在 `plan_wires` 阶段具名拒绝，不再产出断网/乱折返点的 `wireOps` |
| `_route_via_flags` 与 `_require_anchors_on_declared` | LW7 新增的两个辅助函数及其 4 处调用 | **删除函数并全部撤调用**（内部线、boundary `declared`、`wire_routes`、boundary 普通分支恢复直接 `addcomponent.wire_route` / 原 declared 直线） | 消除不安全的 `_route_via_flags` 分流路径；源码内零残留引用 |
| `plan_attachments` `keep` 对 `netflag` 任意顶点分支 | LW7 允许 `netflag` 在非 far-endpoint 顶点 `keep`（依赖 `_route_via_flags` 穿锚） | **移除该 LW7 特化分支**，恢复 pre-LW7 统一 far-endpoint `keep` 规则 | 显式 `keep` 回到原版 far-endpoint 机制，由 `_boundary_target_point` 直接以原锚点为终点走普通 `wire_route`（不依赖 `_route_via_flags`） |
| 显式 `move-with-group`（含 netflag） | pre-LW7 既有机制 + LW7 的 `moving_flag_ids` 排除 | **保留 pre-LW7 原机制**（两点直 stub 平移 `points_after=(start_at, target_point)`）；撤掉仅服务于 `stationary_flag_anchors` 的 `moving_flag_ids` 集合 | 与 main pre-LW7 行为一致，无 `_route_via_flags` 参与 |
| `layout_after_move` `power_symbols` 覆盖检查 | LW7 增加 `still_carried` 放行未配 op 的原地旗 | **回退**为 pre-LW7「受影响线上旗必须有显式 op 覆盖（`used_flags`）」 | 不再静默遗留未声明旗位 |
| `_point_on_runs`（接受 `WireSegment` / runs / 点列）与 `.runs` 调用点、`attachment_preconditions`、`plan_attachments` wire-attr `seg_by_id`、`wire_attr_replacements` | LW7 修复扁平 `Line` 多段假对角误命中 | **完整保留** | `plan_attachments` wire-attr `keep` 仍按真实绘制子边判定 |
| `_internal_tee_points` 用 `own_segment.runs` / `other.runs` 判 T | LW7 修复内部 T 判断假对角 | **完整保留** | `.runs` T 判不误判跨 run 桥接点 |
| 模块/`plan_wires`/`plan_attachments` 文档字符串 | LW7 把裸 netflag 写成可放行 | 恢复原对应段落为 pre-LW7 原文 | 文档与行为一致 |

### `tests/test_037_moveblock.py` 恢复
- 仅用 Python 字符串切片把 `test_a_netflag_anywhere_on_the_wire_refuses_the_redraw` 一个函数恢复为 `git show 9f917475:tests/test_037_moveblock.py` 原文。
- 实测 `git diff 9f917475 -- tests/test_037_moveblock.py` **输出为空**（整文件与 `9f917475` 逐字节一致；相对 HEAD 的 `27 +-` diff 恰好只是撤销 LW7-TEST-FIX 对该函数的改动）。

## 3. 任务 3：flyback 硬冲突有界重试（尽力项 → **已全部恢复转绿**）

- 恢复位置：`_try_island_variants` 的 `if refusing:` 尾部（在 `result.rejected.append(...)` 之后、`return` 之前）。
- 触发与边界条件（全部同时满足）：`feedback is None` 且 `allow_feedback` 为真；`count = len(result.ranked) + len(result.rejected) < budget.max_candidates`；`presentation_spec.grammar_ref == 'flyback'`；`refusing` 含 error-amp `wire-through-body`（`parts[<error-amp>]` 在 objects 中）或 `netlist-partition-mismatch`。
- 先调 `_time_budget_gate(ctx, 'flyback feedback', count, count + 1)`，再调既有 `island_layout.flyback_feedback_block(...)`（`IslandAttachmentError` 具名记 `notes` 返回）。只有 `block is not None` 才以 `allow_feedback=False, feedback=block` 再调一次 `_try_island_variants`（递归函数因此最多执行第 2 层一次，`feedback is None` + `allow_feedback=False` 双保险**严格非递归、最多额外 1 次 `island_page`**）。
- **不恢复** `if feedback is not None: refusing = list(hard_violations)` 非硬项重置覆盖；**不恢复** `soft_floor_violations` 拒图；`GATE_HARD_KINDS` 5 硬 kind 一字未改，重试产出的候选本身仍须通过 5 硬 kind（且 5 个测试内独立 `readability.check` 断言 `not gate.hard_violations` 全过）。
- 原 `island` 拒绝 `reason` 补回 `first [{first.kind}] {' + '.join(first.objects)}` 明细（LW6-COMP2 把 `reason` 改成了不含 kind 名的泛句，导致 `test_068p:53` 的 `'wire-through-body' in result.rejected[0].reason` 失败；保留原泛句前缀，兼容 `tests/gate_skip.py` 的 `GATE_PHRASE`）。
- `test_068p` 原有 4 个 `test_ineligible_page_does_not_attempt_another_placement` 守卫全绿：`budget`（`max_candidates=1` → `count < max_candidates` 为假）与 `attachment`（首排即 `ok` 不触发重试）不进入重试；`direction` / `path` 实测 `flyback_feedback_block` 返回 `None`，不调第 2 次 `island_page`，`count == 1` 原样通过。

## 4. 实测命令与汇总行（全部 `run-tests --mode quick`）

统一命令前缀：
`E:/boardwise/.venv/Scripts/python.exe E:/boardwise/tools/swarm_task.py run-tests --repo E:/boardwise/.tmp_wt/lw7_b_fix --mode quick <文件...>`（显式 Python `.venv` + worktree `src` 的 `PYTHONPATH` + `BOARDWISE_NO_AUTO_DAEMON=1`）

- 基线（改动前，3 文件合跑 `test_054_draw_cli.py test_037_moveblock.py test_068p_flyback_retry.py`）：
  `7 failed, 104 passed in 28.75s` / `L0 quick failed 29.77s` —— 恰为任务书所列 2 + 5 个红项。
- 任务 3 首轮修后仅余 `reason` 缺 kind 名字样：`1 failed, 116 passed in 46.97s`（`test_054`、`test_037`、`test_534` 已全绿）。
- `tests/test_068p_flyback_retry.py` 单文件（补 `reason` kind 后）：
  **`19 passed in 33.77s`** / `L0 quick passed 34.44s`（5 个原 B 测试全部自然转绿，文件内 0 失败）。
- 5 个要求文件合跑（`test_054_draw_cli.py test_037_moveblock.py test_068p_flyback_retry.py test_534_soft_floor.py test_doc_claims.py`）：
  **`238 passed, 2 skipped in 48.54s`** / `L0 quick passed 49.26s`（`0 failed`；2 个 skip 经单跑核实全部来自 `test_doc_claims.py` 既有跳过项）。
- 文档段落位置微调后 `tests/test_doc_claims.py` 复跑：
  **`121 passed, 2 skipped in 4.19s`** / `L0 quick passed 4.82s`，exit 0。

### 邻接回归基线核对（披露用，非任务要求文件）
额外用 `run-tests --mode quick` 跑了 `test_551a_failure_rounds.py test_053b_drawcompiler.py test_520e_label_fallback.py`：出现 `13 failed, 116 passed`。为核实是否本批引起，用 `git show HEAD:<file>` 只读读出原始 `drawcompiler.py` / `moveblock.py` 字节临时覆盖并在 `finally` 恢复原字节（恢复后 SHA-256 逐字节核对一致），同 3 文件基线跑出 **`13 failed, 116 passed`**，`new failures caused by patch: []`、`fixed by patch in neighbors: []`。这 13 个失败是 `base_sha` 既有 LW 转型红（如单模块 069 sec.1 旗座阶梯文案旧钉），不在本批白名单与目标内，未改这些测试、未掩盖，按归属披露给主代理。

## 5. 指定直接探针结果（脚本 `E:/boardwise/.tmp_aa_evidence/lw/lw7_b_fix_work/probes_final.py`，日志同目录 `probes_final.log`）

```
PROBE1 (R2.X9): rc=5, category=facts-missing, detail names R2.X9=True, recovery OK
PROBE1 (R2.9): rc=5, category=facts-missing, detail names R2.9=True, recovery OK
PROBE1 direct dc.compile(R2.X9): ok=False, category=facts-missing, detail contains R2.X9=True
PROBE2 bare netflag MoveRefused OK: the wire w-3v3 carries a non-group attachment on one of its reported points: netflag 3V3 at (630, 605) on (630,605) — 线点上的附着不会被重画保留（重画是正交重建，不是原路径回放）；label / netflag / 认不出的图元 v1 一律拒绝（本机 sch_PrimitiveNetLabel 连读都不存在，SKILL 坑 9）
PROBE2 .runs OK: seg.runs= (((0.0, 0.0), (10.0, 0.0)), ((20.0, 20.0), (30.0, 20.0))) phantom midpoint (15,10) on_consec= True _point_on_runs(WireSegment)= False
ALL PROBES PASSED
```

补充：裸 token `'X9'`（无 `.` 分隔符）在 `CircuitSpec` 解析 schema 层即被以 `rc=5` 拒绝且 stderr 点名 `'X9'`（`nets[1].members[1] is 'X9'; a pin is written '<partId>.<pin>'`），同样硬拒不落图。

## 6. 残余风险与边界
- 本批 `allow_bridge=false`，全部为离线 L0 验证，未做真机立创落图闭环（按 AGENTS §0.4，主代理真机闭环验收前本批只能称「离线目标测试全绿」，不能单独宣称真机可用）。
- `moveblock` 的 `_route_via_flags` 已整体移除：非 far-endpoint 的 `netflag keep`（LW7 新增形态）随之不再支持，回退到 pre-LW7 仅 far-endpoint `keep` / 两点 stub `move-with-group`；需要把线移到旗上时须走显式决策或先整理几何，宁可拒绝不画断网图。
- `test_068p` 的 `flyback` 硬冲突重试虽允许 `netlist-partition-mismatch` 触发 `flyback_feedback_block` 尝试，但 `flyback_feedback_block` 自身资格闸与 `count < max_candidates` 严格约束调用次数（最多 1 次额外 `island_page`），不会引入长超时或多 pass 循环。
