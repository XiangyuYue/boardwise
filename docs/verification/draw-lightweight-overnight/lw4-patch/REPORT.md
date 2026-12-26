# LW4-PATCH：`addcomponent._wire_segments` / `patchpin.wire_segments` 切边审计与消假报告

## 1. 结论与最小改法

- 基线：`base_sha=9fdc614144d3caecac0b0f11b507362da66474b8`，worktree `E:/boardwise/.tmp_wt/lw4_patch`，分支 `task/lw4-patch`。
- **关键审计事实（纠正简报对签名的假设）**：两个函数入参都是 `sch.geometry` 快照字典 `geometry: Any`（内部读取 `wires[*].state.Line` / `state.Points`），**都不是裸 `points` 点列**；因此全仓不存在把连续路径点列直接传进来的 P 类外部调用点。P 形态只能以嵌套 `state.Points = [[x,y],...]`（或 LW3 已定的奇数点扁平回退）出现在 `geometry` 内，本批对这两类**完整保留连续切**。`patchpin.wire_segments` 返回的是**每个线 primitive 一个 `WireSegment`**（`.points` 为该图元报告顶点元组），真正的连续切边发生在下游消费 `zip(points, points[1:])` 的位置。
- **改法（不改签名、不改 `points`、不改图元数量）**：
  1. `patchpin.py` `WireSegment` 新增带默认值字段 `flat_source: bool = True`（扁平数组为 `True`，嵌套点表为 `False`）与只读属性 `runs`：扁平且点数偶数 → `[(points[k], points[k+1]) for k in range(0, len(points)-1, 2)]`；扁平点数奇数或嵌套点表 → `zip(points, points[1:])` 连续切；统一跳过 `start == end`。与 LW3 `avoid_from_geometry`、146 批 `drawlint._wire_segments` 口径完全一致。
  2. `patchpin.py` 内部两处把相邻点当铜线段消费的 T 型判定改读 `segment.runs`：`attachment_on_pin` 的 `through` 分支、`wires_through_pin`。`attachment_on_pin` 的 `endpoints` 成员判定、`wire_endpoints_on_pin`、`primitive_present` 继续读 `.points` / `.primitive_id`，一行未动。
  3. `addcomponent.py` `_wire_segments` 改迭代 `wire.runs`（保留 `net` 过滤、`_finite_pair` 过滤与 `(net, start, end)` 返回元组格式），顶点收集 `wire_vertices` 未动；`avoid_from_geometry`（LW3）一行未动。
  4. `patchpin.wire_segments` 原有的「奇数**数字个数**（缺 x/y 配对，如 5 个数字）抛 `ValueError`」570-D 契约原样保留（注意与「奇数**点数**」区分：`len(coords)%2` 是数字个数，`len(points)%2` 才是点数），离线探针已直接断言复验。
- 代码行数（`git diff --numstat`）：`src/boardwise/engines/addcomponent.py` `+7/-9`（代码仅改 1 行循环 + docstring）；`src/boardwise/engines/patchpin.py` `+24/-14`（代码净增 8 行，其余为 docstring）。总新增行 31 ≤ 50。

## 2. 全调用方审计表（行号基于 base `9fdc614`）

来源分类：`L` = 输入来自 `sch.geometry` 的 `state.Line` / 扁平 `state.Points` 数值数组（由 `geometry` 字典进入）；`P` = 连续路径点序列。下表 21 处 `patchpin.wire_segments` + 2 处 `addcomponent._wire_segments` 的直接入参全部是 `geometry` 快照字典（`state.Line` 均为 L；嵌套 `state.Points` 属 L 入口内的嵌套载荷，按 P 连续切保留），**无 P 类裸点列入口**。

| 调用点（base 行号） | 所在函数 / 用途 | 来源 | 消费对象 | 本批处理 |
| --- | --- | --- | --- | --- |
| `addcomponent.py:764` | `occupied_points` 落点占用采样（供 `landing_spot` / `edit` / `moveblock` / `subcircuit`） | L | 边 `(start,end)` 上的 `_segment_samples`；顶点另由 `:761` `wire_vertices` 加入 | 改走 `wire.runs`；顶点占用集保持不变 |
| `addcomponent.py:980` | `nearest_wire_point` 最近线投影（供 `choose_connection`、`cli.py:37471` edit 补线目标、`:38314` patch-pin 补线目标） | L | 边投影 `_project_on_segment` | 改走 `wire.runs`，不再吸附到假跨段边 |
| `patchpin.py:248` | `attachment_on_pin`（供 `cli.py:34909`、`:35360`） | L | `:256` `points` 成员判定（顶点）+ `:266` `through` 相邻对 T 判定（边） | 仅 `through` 改 `segment.runs`；成员判定不动 |
| `patchpin.py:367` | `wire_endpoints_on_pin`（报告线端点附着） | L | `segment.points` 成员（顶点集，非边） | 不改，继续用 `.points` |
| `patchpin.py:385` | `wires_through_pin`（T 穿线证明，供 `cli.py:38373` `range.wiresThroughPin`） | L | `_on_segment` 跨线边判定 | 改走 `segment.runs` |
| `patchpin.py:400` | `primitive_present`（删线范围核对） | L | `primitive_id` 身份 | 不改 |
| `moveblock.py:240` | `verify_attachments` 的 `wires` id 字典（`:280-303` 消费） | L | `primitive_id` 存在性、`segment.points` 成员（`:303`）与 `_point_on_runs`（`:297`，见残余边界） | 不改 `moveblock.py`；`.points` 与 id 不变故完全兼容 |
| `moveblock.py:351` | `_touched_wires` 找带组脚线（→ `_TouchedWire.points`） | L | `segment.points` 组脚成员（顶点） | 不改，`.points` 不变故行为不变 |
| `moveblock.py:414` | `_internal_tee_points` 同网他线 `others`（`:433` `zip(other.points, other.points[1:])`） | L | 代码按相邻对消费 `.points`（边语义），但文件在本批禁改清单 | 本批不改；已具备 `.runs` 供后续白名单批接入（见 §5） |
| `moveblock.py:474` | `_wires_at` 查其它报告该点的线 | L | `segment.points` 顶点成员 | 不改，行为不变 |
| `moveblock.py:541` | `_stub_offenders` 附件位置避让 | L | `segment.points` 顶点循环 | 不改，行为不变 |
| `moveblock.py:666` | `plan_attachments` 载体搜索 `all_segments` | L | `primitive_id` + `segment.points` 顶点成员（`:679`） | 不改，行为不变 |
| `moveblock.py:1909` | `_host_wire_endpoints` 700AF 端点锚 | L | `segment.points[0]` / `[-1]`（首末点） | 不改，行为不变 |
| `moveblock.py:2881` | 重画后同点序匹配 `redrawn`（`:2884` `_same_wire_points`） | L | 整串 `segment.points` 有序相等；`:2896` 另有 `_point_on_runs` | 不改（`_same_wire_points` 依赖完整点串，改它会破坏重画证明） |
| `moveblock.py:2923` | `netflag_replacements` 重画线匹配 | L | `_same_wire_points(segment.points, ...)` 整串有序相等 | 不改，行为不变 |
| `moveblock.py:3055` | 失败诊断中列出同点其它网名 | L | `primitive_id` 集合过滤 | 不改，行为不变 |
| `cli.py:35169` | 取线最远报告点作回接参考（`:35172` 遍历 `segment.points` 算距离） | L | `segment.points` 点集距离最远者（非相邻对切边） | **无需改 `cli.py`**：不消费边，`.points` 不变 |
| `cli.py:38382, 38383` | patch-pin 删除路径前后 `before_ids`/`after_ids` | L | 仅 `primitive_id` 集合差 | **无需改 `cli.py`**：仅 id 集合 |
| `cli.py:39235, 39236` | insert 删除路径前后 id 集合 | L | 仅 `primitive_id` 集合差 | **无需改 `cli.py`**：仅 id 集合 |
| `cli.py:40161, 40162` | 另一类 patch 删除路径前后 id 集合 | L | 仅 `primitive_id` 集合差 | **无需改 `cli.py`**：仅 id 集合 |

- `addcomponent._wire_segments` 外部导入审计：在 `src/` 与 `tests/` 全文 grep `_wire_segments` / `addcomponent._wire_segments` / import 别名，除 `addcomponent.py` 内部 2 处外**零外部调用方**（`drawlint.py:387` 是同名独立函数且已是偶成对规则；`tests/test_520e_label_fallback.py:73`、`tests/test_isolated_opto_1223.py:37` 是测试自定义同名局部 helper，均非本函数）。
- `cli.py` 全部 7 处直接调用只读 `primitive_id`（6 处）或 `segment.points` 点集（1 处），**没有任何 `cli.py` 调用点需要新增参数或修改**，故 `cli.py` 零改动。
- `patchpin.py` 全文 `.points` 复查：除 `runs` 自身外仅剩 `:274`（`endpoints` 成员）、`:318`（取非脚点作 `at` 落点细节）、`:383`（`wire_endpoints_on_pin` 成员）、`:401`（`wires_through_pin` 成员过滤），全部是顶点成员/坐标语义，无遗漏的相邻对切边。

## 3. 离线探针验证（纯离线，未跑测试套件，未触 bridge/daemon）

- 环境：`PYTHONPATH=E:\boardwise\.tmp_wt\lw4_patch\src;E:\boardwise\.tmp_wt\lw4_patch`、`BOARDWISE_NO_AUTO_DAEMON=1`，脚本断言 `boardwise.__file__` 含 `lw4_patch`。
- 脚本：`E:/boardwise/.tmp_wt/lw4_patch/.tmp_lw4_patch/probe.py`（`.gitignore:42` `.tmp_*` 已忽略）。旧行为基线通过 `importlib` 加载备份的改前 `patchpin.py`（`.tmp_lw4_patch/backup/patchpin.py`）实跑得到，并先断言改前/改后 `wire_segments` 的 `(primitive_id, net, points)` 与图元数量逐字节相等。
- 真实页快照：`E:/boardwise/.tmp_a_side/lightweight_overnight/dev02/lw_r1/post/gate/geometry.json`（本地只读捕获 JSON）。
- 运行命令：`E:/boardwise/.venv/Scripts/python.exe -X utf8 .tmp_lw4_patch/probe.py`（exit 0）。stdout 原文（存档于 `.tmp_lw4_patch/probe.out.txt`）：

```text
SYNTH L4_even_pairs OK; L2 single OK; L3 odd path OK; P nested-4 non-collinear 3 edges 0-lost OK; phantom T removed OK; 570-D odd-number refusal OK
REAL wires=29 old_edges=101 (unique=101, diag=16, zero_len=25)
REAL new_edges=49 (unique=49, diag=0, native_diag_in_true_pairs=0)
REAL true_nonzero_pairs=49 true_zero_len_pairs=16
REAL removed_unique=52 removed_diag=16 removed_phantom_orth=36 removed_zero_or_dup=0
REAL added_phantom=0 missing_true_nonzero_pairs=0
REAL occupied_points unique old=1040 new=620 removed_samples=420 added_samples=0 wire_vertices_kept=78/78
REAL through_pin_matches_at_wire_points old=1 new=0 eliminated_false_T=1
REAL true_run_T_matches_preserved=0/0 lost_true_T=0
ALL PROBE ASSERTIONS PASSED
```

读数解读：
- 合成断言：L 类扁平 4 点 `[0,0,10,0,20,10,30,10]` 切出 `(0,0)-(10,0)`、`(20,10)-(30,10)` 两条且无 `(10,0)-(20,10)`；扁平 2 点切 1 条；扁平 3 点切连续 2 条；嵌套 4 点 `[[0,0],[10,0],[20,0],[20,10]]` 连续切 3 条。**P 类关键断言**：4 个非共线点折线 `[[0,0],[10,0],[10,10],[20,10]]` 经 `addcomponent._wire_segments` 与 `WireSegment.runs` 均返回 **3 条连续边、0 丢段**（含竖直段 `(10,0)-(10,10)`），`points` 仍为 4 点全量；5 点奇数扁平路径也保持连续 4 边。假跨段中点 `(15,5)` 在旧 `wires_through_pin` 误报 `["w1"]`、新实现返回 `[]`；真边中点与嵌套 P 竖边中点仍正确识别 T。570-D 奇数数字 `[0,0,100,0,200]`、`[0,0,100]` 仍抛带 `wire #0` 的 `ValueError`。探针运行中仅有的一处格式化报错是脚本打印行把 `(net,a,b)` 三元组直接解包成二元边，与生产代码无关，修正后复跑 exit 0。
- 真实页消假：29 条 wire 全部扁平偶数点、0 嵌套。真实端点对共 65 对，其中 16 对为宿主重复点构成的零长对（`p_{2k}==p_{2k+1}`，非铜线段），真实非零绘制段为 **49 条**（原生斜线段 **0** 条）。改前 `_wire_segments` 产出 101 条边（含 **16 条假斜线**与 25 条零长相邻对）；改后产出 **49 条边，斜线 0 条**，消除假斜线 **16** 条 + 假跨段正交边 **36** 条（合计消去 52 条非真实非零边）。充要校验：每条新边都属于真端点对集（`added_phantom=0`），且每条真非零端点对都在新边集中（`missing_true_nonzero_pairs=0`）——**0 幻影边、0 误删真实非零边**；16 个零长对的坐标点作为顶点仍在占用集中。
- 顶点占用保护：`occupied_points` 唯一占用点由 1040 降至 620（去掉 420 个假跨段边上的采样点，新增 0 个），78/78 个线报告顶点全部保留（组件原点收集代码未动）。
- 真实页 T 判定：以全页 78 个线报告点作探针点，`wires_through_pin` 命中由旧 1 次降为 0 次（消除 1 处落在假跨段上的假 T），新结果与按真实 `runs` 独立计算的期望命中完全相等（`lost_true_T=0`）。该页旧假跨段多斜穿空白或已被点成员覆盖，在 patch-pin 目标吸附/落点避让上的收益主要体现为去掉假边投影目标与假边障碍采样。

## 4. 文档同步与唯一 pytest 自检

- `docs/draw.md` 在 `### move-block v2: single-part re-orientation` 小节证据段前原位新增 2 行（3 个 diff 新增行含空行）英文事实说明，写清偶数点扁平 `state.Line` 端点对切、奇数点与嵌套 `Points` 连续切、`WireSegment.points` 顶点身份不变、`runs` 只供线段消费；未动 `## Preflight` 位置及任何既有 claim 字面句。
- 唯一允许 pytest 命令：`E:/boardwise/.venv/Scripts/python.exe tools/swarm_task.py run-tests --repo E:/boardwise/.tmp_wt/lw4_patch --mode quick tests/test_doc_claims.py`

```text
121 passed, 2 skipped in 3.76s
L0 quick passed  4.4s  E:\boardwise\.tmp_wt\lw4_patch\.tmp_release_checks\v0.6.9-rc.3\quick-d9af19d5fe\result.json
exit code: 0
```

## 5. 残余边界与未做项

1. `moveblock.py` 内部仍有 3 处把 `segment.points` 当连续路径做「在线段上」判断（不在本批白名单、禁改）：`_point_on_runs`（`:3322` 相邻对循环，被 `:297`、`:2896` 调用）与 `_internal_tee_points` 的 `own_runs`/`other.points`（`:418`、`:433`）。本批保持 `.points` 不变使它们行为与改前完全一致（未变坏也未消假）；后续若白名单放行 `moveblock.py`，可把这些纯 run 消费点直接换成现成的 `segment.runs`，而 `_same_wire_points` 等点串同一性比较必须继续用 `.points`。
2. `WireSegment` 新增字段 `flat_source` 参与 dataclass 相等性比较：全仓 grep `WireSegment(` 确认生产构造仅 `patchpin.wire_segments` 一处、`tests/` 零直接构造；同一 `geometry` 多次读取结果相等，不会把同一线误判成两条。`test_611` 的契约行为（单图元单对象、`.points` 全量、奇数数字拒绝）已在离线探针中逐项断言通过，但按任务纪律未直接运行 `test_611` pytest。
3. 本批按任务纪律只做纯离线几何快照验证（`geometry.json` 是历史真机捕获件，非本次真机回读），未做真机 `edit apply`/`move-block` 落图 + Protel2 逐脚对拍 + 原生 PNG 闭环；合入后首次真机局部补线/移动若涉及 `occupied_points`/`nearest_wire_point`/`wires_through_pin` 路径，需按 §0.4 做真机闭环才算宿主可用。全程未启动/触碰 bridge、daemon 或立创进程，无后台残留子进程。
