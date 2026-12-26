# LW3-OBST：`avoid_from_geometry` 扁平 `Line` 切边消假对角障碍实测报告

## 1. 问题与改动

- 位置：`src/boardwise/engines/addcomponent.py` `avoid_from_geometry`（仅改函数内切边逻辑与对应 docstring 一句）。
- 根因：旧实现对提取后的 `points` 一律 `zip(points, points[1:])` 连续切边。而活宿主扁平 `state.Line` 在点数偶数时是 SVG `<polyline>` 分段端点对 `(p0,p1),(p2,p3)…`（`drawlint._wire_segments` 146 批 24/24 实测口径），段间首尾不一定相连，连续切会造出根本不存在的假对角线/跨段边，进入 `ObstacleField.edges` 后误导重布线绕路或 `no_clean_route`。
- 改后口径：
  - 点收集（`field_own_vertices` / `field_blocked`）逻辑完全不动；
  - 嵌套点表（`line[0]` 为 list/tuple）：`segs = list(zip(points, points[1:]))`（始终连续路径）；
  - 扁平序列：点数奇数 `segs = list(zip(points, points[1:]))`（奇数路径回退）；点数偶数 `segs = [(points[k], points[k + 1]) for k in range(0, len(points) - 1, 2)]`（分段端点对切）。
  - `start == end` 跳过与 `(start[0], start[1], end[0], end[1])` 四元组格式保持不变。
- 受影响的真实消费方（仅这些经 `avoid_from_geometry.edges` 受益）：`edit apply` 普通补线 `wire_route`（`cli.py:37502`）、`patch_pin` 补线（`cli.py:38329`）、`insert` 补线（`cli.py:39139`）、`moveblock._redraw_field`（`moveblock.py:1557`）。`_al_build_field` 只取恒空的 `boxes` 不受影响；`draw apply` 整图落图按计划坐标画，不经此函数。
- 明确未动的相邻边界：`patchpin.py` 与 `addcomponent._wire_segments`（`ac:660-682` 落点 / T 接占用判定）本批未改；`cli.py`、`moveblock.py`、`tests/**` 均未改。

## 2. 离线验证命令与实测读数

运行环境：`PYTHONPATH=E:\boardwise\.tmp_wt\lw3_obst\src;E:\boardwise\.tmp_wt\lw3_obst`、`BOARDWISE_NO_AUTO_DAEMON=1`，脚本内 `assert 'lw3_obst' in boardwise.__file__`。探针脚本位于本地忽略目录 `.tmp_lw3/probe.py`（单进程纯离线，未触 bridge/daemon）。

### 2.1 探针 stdout 原文

```text
SYNTH flat_4_even_pairs: edges=[(0.0, 0.0, 10.0, 0.0), (20.0, 10.0, 30.0, 10.0)]
SYNTH flat_2_single: edges=[(0.0, 0.0, 10.0, 0.0)]
SYNTH flat_3_odd_path: edges=[(0.0, 0.0, 10.0, 0.0), (10.0, 0.0, 10.0, 10.0)]
SYNTH nested_3_path: edges=[(0.0, 0.0, 10.0, 0.0), (10.0, 0.0, 10.0, 10.0)]
SYNTH nested_4_still_path: edges=[(0.0, 0.0, 10.0, 0.0), (10.0, 0.0, 20.0, 0.0), (20.0, 0.0, 20.0, 10.0)]
REAL net='CANH': len(edges)=48 len(own_edges)=0 total=48 diag=0 non_orth_or_zero=0
REAL net='': len(edges)=48 len(own_edges)=0 total=48 diag=0 non_orth_or_zero=0
REAL ALL-WIRES COMPARE: old_edges=76 (old_diag=13) new_edges=48 removed_total=28 removed_diag=13 removed_phantom_orth=15 added_new=0
ALL PROBE ASSERTIONS PASSED
```

真实几何输入：`E:/boardwise/.tmp_a_side/aa_verify/dev02/host4_best/post/gate/geometry.json`（只读本地捕获快照，非活宿主写入）。该页调用 `avoid_from_geometry(geom, 'CANH')` 与 `avoid_from_geometry(geom, '')` 所得 `edges` 斜线边数均为 **0**（每条边 `x1==x2` 或 `y1==y2` 且长度 >0）。对比旧切法：旧 76 条边（含 13 条假斜线）→ 新 48 条边（0 斜线），消除假边共 **28** 条（13 条假斜线 + 15 条不存在的正交跨段边），新增误切边 **0** 条（`added_new=0`，真实边零丢失）。

### 2.2 文档一致性秒级自检（唯一 pytest）

命令：`E:/boardwise/.venv/Scripts/python.exe tools/swarm_task.py run-tests --repo E:/boardwise/.tmp_wt/lw3_obst --mode quick tests/test_doc_claims.py`

```text
121 passed, 2 skipped in 4.02s
L0 quick passed  4.66s  E:\boardwise\.tmp_wt\lw3_obst\.tmp_release_checks\v0.6.9-rc.3\quick-6b9e8dcb7e\result.json
```

（注：首次在 `REPORT.md` 落盘前运行因报告内链接尚未落地报 `1 failed, 120 passed, 2 skipped`；`REPORT.md` 写入后复测全绿。）
