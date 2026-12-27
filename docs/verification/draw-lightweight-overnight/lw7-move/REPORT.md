# LW7-MOVE-NETFLAG：局部 `move` 旗附着线电气安全打通 + `.runs` 切边收尾

- worktree：`E:\boardwise\.tmp_wt\lw7_move_netflag`，分支 `task/lw7-move-netflag`，基线 `base_sha=c6d8b1fcbf91b8318c2a4640c016680e28b6fddb`。
- 文件域（严格白名单）：`src/boardwise/engines/moveblock.py`、`docs/draw-agent-workflow.md`、`docs/verification/draw-lightweight-overnight/lw7-move/`（`REPORT.md`、`smoke.py`、`smoke_results.json`）。未改 `cli.py` / `agentadjusted.py` / `tests/` / `lcedaapply.py` / 共享热文件。全程离线（`BOARDWISE_NO_AUTO_DAEMON=1`），零 bridge/立创接触。

## 1. 前因后果与根因窄读

岳批准打通局部 `move` 在旗附着线上的 v1 拒绝。真实拒因来自 `E:/boardwise/.tmp_a_side/lightweight_overnight/dev02_r4/r2/phase1_receipt.json` 顶层 `liveAgentAdjustedRefine.attempts`（注意不在 `steps` 下，`steps.liveMove` 为 null）：对 `D38` 连续尝试 `(dx,dy)=(20,0)/(-20,0)/(0,20)/(0,-20)/(40,0)` 全部 `planRc=5`，stderr 原文：

```text
boardwise edit plan: the wire 4bd0ede09b2a7a6a carries a non-group attachment on one of its reported points: netflag GND2 at (795, 400) on (795,400) — 线点上的附着不会被重画保留（重画是正交重建，不是原路径回放）；label / netflag / 认不出的图元 v1 一律拒绝（本机 sch_PrimitiveNetLabel 连读都不存在，SKILL 坑 9）
```

根因链（精确行号基于 `base_sha`）：
1. 代理跑的是普通平移 `--move`（`move-propose` 工单不含 `attachmentDecisions`/`afterInput` 对），`cli.py:34307` `decisions=None` → `cli.py:34473` 调 `moveblock.plan_wires(geometry, planned_group, pins, dx, dy)`（`attachment_ops=None`）。
2. `plan_wires` 在 `moveblock.py:2422`（旧行号）算 `strays = _far_points(geometry, exclude=group_ids | attachment_ids)`，把 `ComponentType="netflag"` 的电源/地旗也算成 stray；只要旗锚点出现在被拆导线的 reported `points` 里就在 `:2475` 抛 `MoveRefused`。
3. 即便显式给 `attachmentDecisions`，旧 `plan_attachments` 的 `netflag` `keep` 只接受 far endpoint 且非 T，非 far 的内部 reported 点（如中点 `(350,350)`，far 为 `(500,350)`）同样被拒（本批 smoke 已实测原实现报 `keep 只能保留在原 far endpoint`）。

### 窄读流程表（group / non-group / 重画与宿主桥接）

| 环节 | 位置（base_sha 行号） | 事实与机制 |
| --- | --- | --- |
| 组与触及线判定 | `_group_pin_index`/`_touched_wires` `:327–367` | `group` 由 `resolve_group` 按位号解析出 `Part`；器件引脚坐标进 `group_pins`。凡 reported `points` 含组内脚坐标（非必须首尾点，因宿主点表重排）的导线进 `touched_wires`：`hits=1` 为边界线，`hits=2` 为内部线，`>2` 拒绝。 |
| group / non-group 附着 | `_far_points` `:1371–1402`、`plan_wires` `:2422` | `group_ids` = 被移动件 `primitive_id`；`attachment_ids` = 已进 `attachment_ops` 的附件 id。`exclude=group_ids \| attachment_ids` 之外的所有 `components` 原点（其它普通件 origin、`netflag` 旗）与 `netlabels` 都是 `strays`（non-group 附着）。普通件非移动 pin 不在 `strays` 中（只要在新路由上仍连上即可）。 |
| 已有 `plan_attachments` 支持面 | `plan_attachments` `:549–954` | 已有 700S/T/AB 合同 `PlanAttachmentOp`：`keep`（非 `wire-attr` 须恰好 far endpoint、非 T）、`move-with-group`（仅 2 点正交直 stub，需全页 `page_pins` 证 stub 上无其它脚/附件）、`move-to`（仅 `netlabel`）。`wire-attr`（V4 `Attribute Key=Name`）支持 `keep` 换 id。 |
| 旗/标签为什么不能直接 `modify_primitive` 平移 | docstring `:7–18`；`netflag_replacements` `:2902–2918` | 宿主移动器件不拖旧线（`sch.modify_primitive` 移件后旧线留原地）；且宿主**拒绝**对 netflag 执行 `sch.modify_primitive`，故 700T4 的 `move-with-group` 旗写操作是 `sch.delete_primitives` + `sch.place_power`（id 变，按同 kind/net/`to` 点/rotation + 重画线终点唯一替换回验）。 |
| 重画怎么画、宿主怎么把旗接回网络 | `cli.py:39970–39988`；`protocol.py` `sch.place_wire` `:1644`、`sch.place_power` `:1692`、`sch.delete_primitives` `:1722`、`sch.modify_primitive` `:1748` | `moveblock` 规划 `WireMove.points_after` → `cli.py` 先 `sch.delete_primitives` 删旧线（`postcondition_problems` 坑 46 要求旧 id 不在页上），再一次 `sch.place_wire(points=points_after, net=item.net)` 画整条正交折线（`net` 为空则不传 `net`）。只要重画铜线仍经过原地未动的旗锚点 `(x,y)`，宿主铜接触即把旗所在网接回导线；无需改旗原语。 |
| 离线 after-proof 入口 | `layout_after_move` `:3413`、`review_move_after` `:4338`、`postcondition_problems` `:2952`、`agentadjusted.plan_layout_move` `:2159` | 顶部 docstring 声明模块不连 bridge（输入为 `sch.geometry` dump / `sch.component_pins` / `sch.netlist` 快照）。离线链为 `layout_after_move`（把 ChangePlan 投影到 `LayoutPlan`）+ `review_move_after`（`readability.derive_netlist` UF 逐脚分区同一性 + `readability.check` + `collinear_wire_overlaps`）。 |

## 2. 方案原理（选 brief ④.2b：旗锚点原地不动，作为必经显式顶点纳入重画正交连线树）

**为什么选原地保旗而不是删旗重放/搬旗**：
- 原地保旗不改旗 `primitive_id`、不改旗 `Net`/`Name`、不改 `rotation`、不删不建（零 id 漂移、零 `place_power` 换旗风险）。
- 关键约束：`cli.py:34538` 只有在 `decisions is not None` 时才把 `attachment_ops` 写进 `ChangePlan`。裸 `--move`（真实失败路径）的 `plan.change.attachment_ops` 恒为空，执行器不会替我们搬任何旗；因此「原地保旗 + 重画线必经旗锚点」是唯一不改 `cli.py` 就能让裸 `--move` 在真机执行器闭环的数学充分方案。

**改动点（全部在 `moveblock.py`）**：
1. `plan_wires` `strays` 分流：把 `kind == "netflag"` 从 non-group 一刀切拒绝中分离；`netlabel` 与普通件 origin/未知组件继续走原 `non-group attachment` 拒绝文案（仅尾注从 `label / netflag` 改为如实的 `netlabel`）。对线上每个原地保留旗锚点校验：旗有非空网名、且若导线 `segment.net` 非空则须等于旗网名（否则拒绝，不猜跨网归属）、不直压本次移动脚的旧脚点（直压脚且要搬须显式 `move-with-group`）。
2. `_route_via_flags`（新增内部助手）：
   - 先试普通避障路由 `wire_route(start, target, avoid=route_field(net, start, target, *anchors))`，若已覆盖某旗锚点所在真实线段（`_on_stub` 逐连续边判），把该锚点插入折线使其成为**显式顶点**（不引入折弯、零绕路）；
   - 不能一次直线路由覆盖全部旗锚点时，按离 `start` 曼哈顿距离升序逐腿 `wire_route(cur, anchor)` → 最后 `wire_route(cur, target)`，全部走 `route_field`（`_redraw_field` + 同网避障，且把 `start`/`target`/各旗锚点放进 `exclude` 免被自身旗原点 block）；
   - `cleaned` 合并相邻重复点、折叠非旗锚点的共线冗余中间点（旗锚点一律保留为显式顶点），`finish` 断言每段轴对齐（非正交直接 `MoveRefused`）且每个旗锚点都在 `points_after` 顶点集中。任一腿无净通路即抛 `MoveRefused`，绝不退回擦线/断旗假路。
   - 边界线、内部线（`moved(pin_a)` 到 `moved(pin_b)` 之间串过原地旗锚点）与显式 `wire_paths`/`wire_routes` 分支都覆盖：声明路径若绕开原地旗锚点，由 `_require_anchors_on_declared` 具名拒绝。
3. `plan_attachments` `netflag` `keep` 扩展：`item.kind == "netflag"`（非 `wire-attr`）允许 `to_at=from_at` 落在原线任一 reported point（不再仅限 far endpoint），仍要求非移动脚点、非 `_wires_at` junction；`netlabel` `keep` 与 `move-with-group` 的全部旧条件一字未动。
4. `layout_after_move` 受影响线旗覆盖（`:3906` 一带）：未在 `used_flags` 中的旗，若仍被投影后 `wire_points` 中某条**同网**线段的真实折线边（`_point_on_runs` 对有序 `points_after` 用连续对）经过，视为「原地旗仍被重画铜线载住」放行投影；随后 `review_move_after` 的 `derive_netlist` UF 逐脚分区与 `readability.check` 独立重证（并未绕过 after-proof）。直压移动脚的无主旗旧守卫（`:3836`）保持不变。

### 为什么数学上保证连通（UF 不变量）
- 原图：旗 `F` 锚点 `p=(x,y)` 在旧线 `W` 上，故 UF 中 `find(F) == find(W)`，连到 `W` 的所有 pin/旗属同一分量 `C`。
- 新图：旗 `F` 在画布上纹丝不动（位置、网名、`rotation` 均未变）；新重画折线 `P_new` 的顶点集显式包含 `p`（且 `P_new` 每段为轴对齐铜线），故宿主铜接触/`readability._on_polyline`/`segment.runs` 均给出 `find_new(F) == find_new(P_new)`。
- 对边界线，`P_new` 从移动后脚点 `moved(pin)` 连到原 far/keep 终点 `target_point`（原外部连接锚点），故 `moved(pin)` 与外部锚点仍在同一分量；对内部线，`P_new` 连接 `moved(pin_a)` 与 `moved(pin_b)` 并经 `p`，故原内部两 pin 与旗 `F` 仍属同一分量。
- 防串网：路由走 `_redraw_field`（异网导线顶点为 blocked point、异网 run 为 foreign edge、非移动件 origin 为 wall）+ 移动后 `check_target_free`；`netlist_differences`（逐脚 pin-mates/网名映射）与 `postcondition_problems` 的 `live`/`canvas` 双腿 + `review_move_after` 的 `derive_netlist` pin 分区同一性三重校验兜底，任一网表漂移即拒（exit 2 / after review not ok）。

## 3. `.runs` 切边尾巴修复（LW4-PATCH 遗留）

- `patchpin.WireSegment.runs`（`patchpin.py:142–152`）已实测确认返回 `tuple[(start, end), ...]`：扁平 `Line` 偶数点且 `flat_source=True` 时按 `(p0,p1),(p2,p3)…` 成对取真实绘制子边；奇数点或嵌套列表按连续路径取。
- `_point_on_runs(point, source)`（原 `:3322`）：现支持三种无歧义输入——
  1. `patchpin.WireSegment` 实例 → 直接用 `source.runs`（杜绝扁平 `Line` 段间假对角）；
  2. 显式 `(start, end)` 子边序列（如 `seg.runs`）→ 直接用这些子边；
  3. 有序折线点列（`LayoutSegment.points`、声明/投影的 `points_after`、`fixedjunctions` 传入的 `(left, right)`）→ 仍按连续对 `zip(points, points[1:])`（这些对象本来就是有序路径，不是宿主扁平 `Line` 点集，行为不变）。
- 传 `WireSegment` 的调用点已改为传 `segment` 本身：`attachment_preconditions`（旧 `:297`）、`plan_attachments` `wire-attr` `keep`（旧 `:769`，经 `seg_by_id` 取回 `WireSegment`）、`wire_attr_replacements`（旧 `:2896`）。
- `_internal_tee_points`（`:418`/`:433` 一带）：`own_runs` 改为本线 `WireSegment.runs`，`other` 子边循环改为 `other.runs`，不再把 `zip(other.points, other.points[1:])` 的段间假边当共线 T 载体。
- `_same_wire_points` **完全未改**（继续精确比较 `.points` 有序点集，仅 2 点线允许整体首尾颠倒）。

## 4. 离线验证实测结果（`smoke.py` → `smoke_results.json`）

命令（离线单进程）：
```powershell
$env:PYTHONPATH = 'E:\boardwise\.tmp_wt\lw7_move_netflag\src;E:\boardwise\.tmp_wt\lw7_move_netflag'; $env:BOARDWISE_NO_AUTO_DAEMON = '1'
& 'E:/boardwise/.venv/Scripts/python.exe' -X utf8 docs/verification/draw-lightweight-overnight/lw7-move/smoke.py
# 输出原文：
# SMOKE OK {"case1": true, "case2": true, "case3": true}
# Case1 plain points_after: [(220.0, 350.0), (350.0, 350.0), (500.0, 350.0)]
# Case3 phantom before/after: True False
```
脚本内断言 `boardwise.__file__` 含 `lw7_move_netflag`；通过 `SourceFileLoader` 加载基线备份 `.tmp_lw7m/moveblock.py.orig`（若不存在则从 `base_sha` 用 `git show` 取原文件）做同脚本 before/after 对照，不修改任何 `tests/` 文件。

| Case | 实测读数与断言结果 |
| --- | --- |
| Case 1（2 器件组 `R1,R2` + 外部 `R3,R4`，GND2 边界线 reported 中点 `(350,350)` 挂 `netflag GND2`（far 为 `(500,350)`），`dx=20, dy=0`） | **修复前必拒对照**：原 `plan_wires` 抛与线上同型的 `non-group attachment ... netflag GND2 at (350, 350) on (350,350)`；原 `plan_attachments` `keep` 抛 `keep 只能保留在原 far endpoint`。**修复后放行**：裸 `plan_wires`（`attachment_ops=None`）`points_after=[(220.0,350.0),(350.0,350.0),(500.0,350.0)]`，旗锚点为显式顶点且全段正交；独立几何并查集（按 `.runs` 连 pin/线/旗 + 同网旗合并）断言 `ufPinPartitionEqual=true`（`R1.2` 与 `R3.1,R3.2` 仍同属 `GND2`，`R1.1,R2.2` 与 `R2.1,R4.2` 各自网络不变、无跨网合并、无掉网）；`mb.netlist_differences == []`；`postcondition_problems` 对裸 `plan_plain`（`attachment_ops=()`）与显式 `keep` `plan_keep`（含 `flag0` 原地 `to_at` 校验）均 `all_satisfied=True`；`layout_after_move` + `review_move_after` 对 `plan_plain`（`flag_indices={}`）与 `plan_keep`（`flag_indices={flag0:0}`）均 `ok=True`；`agentadjusted.plan_layout_move`（`edit plan --move --layout` 的引擎入口）完整产出 `.after.json` 且 `after_proof['review']['ok'] is True`；备选位移 `(-20,10)` 也得正交解 `[(180,360),(350,360),(350,350),(500,350)]`。 |
| Case 2（安全负控） | ① 线上有 `netlabel` → 仍抛 `non-group attachment` 拒绝；② 线上有普通件原点 `part U9` → 仍抛 `non-group attachment` 拒绝；③ 导线 `Net='VCC'` 与旗 `GND2` 网名冲突 → 抛 `旗网名与导线网名不一致或为空`；④ `wirePaths` 声明路径绕开 `(350,350)` 旗锚点：无 decision 时被 `no decision for 'layout:flag:0'` 拒，给合法 `keep` ops 时被 `declared route does not pass through the stationary netflag anchor (350, 350)` 具名拒；⑤ after-proof 敏感性变异：在模拟回读 `after_geometry` 中删掉这面旗 → `postcondition_problems` 返回 `all_satisfied=False`，canvas 原文 `the netflag layout:flag:0 ('GND2') the plan keeps or carries is not on the page — the attachment vanished`（证明 after-proof 未被旁路）。 |
| Case 3（`.runs` 切边） | 扁平 `Line=[0,0,10,0,20,10,30,10]` 的 `WireSegment.runs` = `[((0,0),(10,0)), ((20,10),(30,10))]`；修复前 `_point_on_runs((15,5), seg.points)` 为 `True`（假对角误判复现），修复后 `_point_on_runs((15,5), seg)` 与 `_point_on_runs((15,5), seg.runs)` 均为 `False`，真实段中点 `(5,0)`、`(25,10)` 均为 `True`；`_same_wire_points` 点集语义断言不变。 |

## 5. 定点只读既有测试（全部经 `swarm_task.py run-tests --mode quick <单文件>`，L0，零改 `tests/`）

注意 `run-tests` 会在首个非零 pytest 退出码处停止后续文件，故对每个文件单独调用一次 `run-tests` 以取得完整逐文件读数。

| 测试文件 | 结果 |
| --- | --- |
| `tests/test_037_moveblock.py` | **204 passed, 1 failed**（唯一失败：`tests/test_037_moveblock.py::test_a_netflag_anywhere_on_the_wire_refuses_the_redraw`，`:473` `DID NOT RAISE MoveRefused`，专钉旧「netflag 在线上任意点一律拒绝」断言） |
| `tests/test_700s_attachment_move_plan.py` | 29 passed |
| `tests/test_700s2_move_after.py` | 29 passed |
| `tests/test_700t_after_proof.py` | 48 passed |
| `tests/test_offline_move_plan.py` | 54 passed（其中 `test_an_attachment_on_an_affected_wire_is_refused` 用 `netlabel` 钉 `non-group attachment`，保持绿） |
| `tests/test_711j_internal_t_paths.py` | 12 passed |
| `tests/test_700t_netflag_replacement.py` | 11 passed |
| `tests/test_700t_v4_wire_attr.py` | 24 passed |
| `tests/test_700t_attachment_apply.py` | 22 passed |
| `tests/test_700ab_attachment_move_to.py` | 42 passed |
| `tests/test_700af_shared_wire_junctions.py` | 22 passed |
| `tests/test_700al_group_shared_t.py` | 6 passed |
| `tests/test_doc_claims.py` | **121 passed, 2 skipped，exit 0** |

**需 Wave B 统一对齐的旧拒图断言节点清单（仅 1 条）**：
- `tests/test_037_moveblock.py::test_a_netflag_anywhere_on_the_wire_refuses_the_redraw`（函数名/断言专钉带 netflag 即 `MoveRefused`；建议 Wave B 改为钉「netflag 原地保锚点连通等价」或「netlabel/脱旗仍拒」，由主代理统一处理，本批未改测试文件）。
其余 11 个 moveblock 相关测试文件合计 503 passed / 0 failed（其中 `test_037` 为 204 passed）。

## 6. `cli.py` 审计结论（未改 `cli.py`）

`cli.py` **不存在需要追加修改才能跑通本方案的第三道拦截点**，两条路径均复用现有执行与回验链：
- **裸 `--move`（无 `attachmentDecisions`，覆盖 `move-propose` 工单和纯 `--designators/--dx/--dy`）**：`cli.py:34473` 调 `plan_wires` 得已串旗锚点的 `wire_ops`；`cli.py:34538` 不写 `attachment_ops` → `plan.change.attachment_ops=()`；`cli.py:40594` 的 `.after.json` 强制门槛条件是 `if plan.change.attachment_ops or reoriented:`，对本 v1 无 ops 计划为 False（不要求 sidecar），直接进入 guarded apply：`cli.py:39608` 写前 `postcondition_problems`、`cli.py:39971–39984` 按 `points_after` 调 `sch.place_wire`（不触碰旗原语）、`cli.py:40124` `netlist_differences` + `40130` 写后 `postcondition_problems`（`islands` 逐脚 mates + `wire_ops` 端点/网名 + 坑 46 旧线删除）。这些函数在本批 smoke 模拟写后几何上全部实测 `all_satisfied=True`。
- **显式 `attachmentDecisions`（含 `netflag` 非 far 点 `keep`）**：`cli.py:34319–34334` 沿用既有契约要求 `-o` 与 `afterInput` 文件对，`cli.py:34576–34600` 调 `agentadjusted.build_after_proof`（内部即 `layout_after_move` + `review_move_after`，本批已验证 `ok=True`）写 `.after.json` 并在 `review.ok=False` 时 exit 5；`cli.py:40594` 随后用 `verify_after_proof` 核对 sidecar。注意给非 far 旗 `keep` 时，`afterInput.flagIndices` 需包含该旗 id → layout flag index 映射（与所有显式附件单一致），否则 `layout_after_move` 按「缺映射」诚实拒绝。
- 离线 `agentadjusted.plan_layout_move`（`agentadjusted.py:2243–2254`）：未给 `attachmentDecisions` 且无 `wirePaths` 时传 `attachment_ops=None` 调 `plan_wires`，随后 `layout_after_move` 用 `used_flags={}`——已由本批 `layout_after_move` 的「同网 after run 仍载住原地旗」判定放行并通过 `review_move_after`（`planLayoutMoveAfterProofOk=true`）。

## 7. 给主代理真机验证的推荐参数与边界

本批为纯离线交付，**真机未验收**（`test v4` V4 白名单、`bridge-real` 全局锁、`allow_bridge=true` 与 R1–R3 由主代理统一执行）：
1. 复现 `dev02` 场景的轻量命令（在 V4 `test v4` 新建/指定测试页、宿主状态经岳确认后）：
   - `boardwise bridge status` + `doc.list` 核对焦点工程逐字为 `test v4`；
   - 裸移动：`boardwise edit plan --move --designators D38 --dx 20 --dy 0 -o <move-plan.json> --json <move-result.json>`（也可带 `move-propose` 产出的普通工单 `--work-order <work.json>`，只要工单不含 `attachmentDecisions`）；随后 `boardwise edit preview <move-plan.json> --json <preview.json>` → 授权后 `boardwise edit apply <move-plan.json> --json <apply.json> --project "test v4"`。
   - 也可试真实 case 原参数族 `dx/dy ∈ {±20, ±40}`（网格 5 倍数）。
2. 真机验收重点看：`edit plan` rc=0 且不再出现 `non-group attachment ... netflag`；`edit apply` 后 `postcondition_problems` 与 `netlist_differences` 均通过；执行**宿主保存 → 关闭并从磁盘重新加载 → 宿主 `Protel2` 逐脚对拍 + 原生渲染 PNG 亲看**（AGENTS §0.4 真机闭环），确认 `GND2` 旗仍挂在新走线铜皮上、无断线无跨网短接。
3. 仍需注意的真机边界：宿主 `sch.place_wire` 重画一条多点折线后，`state.Line` 是否保留所有共线中间顶点取决于宿主自身表示——本方案对 `attachment_ops=()` 的裸 `--move` 只依赖线两端点与 UF 网表，不依赖旗锚点必须作为宿主 reported 顶点存在（电气接触由铜线真实经过该坐标保证）；显式 `keep` 行在 `postcondition_problems:3155` 用 `wire_endpoints_on_pin` 查 `segment.points` 含 `to_at`，因 `to_at` 在线的折点（非共线冗余点已被保留或走腿端点），正常会被报告，若宿主合并共线点导致 `keep` 报「no wire ends at」应如实回报而不放宽守卫。

## 8. 预算与纪律记录

- 单进程离线脚本，无 multiprocessing/线程池 fan-out，无后台残留 daemon；pytest 全部走 `swarm_task.py run-tests`（自带独立 `--basetemp` 与 L0 `quick` 机器闸，未跑 L1/L2/L3 或全量）。
- 工具调用说明：总耗时约 15 分钟（低于 30 分钟上限）；工具轮次略超 32 次软目标，主因是前 4 次大段补丁脚本在写盘前因 JS 字符串转义/CRLF/缩进匹配失败安全中止（零半成品写入），后切换 `apply_patch` 与 `tools.edit` 一次落盘成功。
