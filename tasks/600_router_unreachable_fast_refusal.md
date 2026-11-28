# 600R：不可达路由在 A* 前快速拒绝

> 2026-11-25。状态：实现与聚焦验收完成，未提交、未推送。
> 编号用 600R 区分并行线的 600 owner 计数修复（R=router）。

## 证据

- 0.6.3 全量 2013.69s；596 第二轮 2718.19s，final 3100.49s。
- 同一 panel compile 实测 438.24s：48 次 `Router.route` 占 393.68s，
  `_panel_channels` 43.23s；`_chain_and_shelf_layout` 0.019s、
  `_part_texts` 0.035s、`readability.check` 0.058s，布局/文字缓存不值得做。
- 详细拆分 501.31s：`route=453.12s`，其中 `_cost_field=27.48s`，
  正向搜索=425.64s。六条 `result=None` 的路由合计约 402s；它们的
  `_cost_field` 只有 5 个节点，start 不在场中，却仍做全页 A*。
- 同机 0.6.3 快照 518.46s、当前树 398.14s，环境波动大；不能用墙钟比
  宣称新代码回归。此次优化以调用路径与相同输出为证，不修改测试数量、
  variant、预算、成本、worker 或碰撞规则。

## 最小改动

`router.route` 在 `field = self._cost_field(goal_nodes)` 后增加：

```python
if (
    field is not None
    and self._in_bounds(start_node)
    and all(self._in_bounds(node) for node in goal_nodes)
    and not self._wall(start_node)
    and start_node not in field
):
    return None
```

正确性：`_cost_field` 在完整 lattice 限额内以 `_wall` 为阻挡，忽略
turn、跨越成本和 collinear 约束，是实际路由图的**超图**。只有 start 非 wall、
start/goal 都在 bounds 内时，真实路径存在才能推出 start 必在 field；此时
field 不含 start 才等价于不可达。`field=None`（过大/无 goal 可站立）仍走原
Manhattan 回退，`start in goal_nodes` 的提前成功在 field 构建前，成功路径及
同成本 tie 的堆序完全不改。

**边界反例（两轮探针抓出，必须保留）**：A* 允许 start 在 corridor 外，
也允许目标在 corridor 外，下一步才进入场覆盖的 lattice；因此「不在 field」
不能单独作为拒因。首轮只按 start-not-in-field 把成功路径误拒。第二轮又实测
八条被误拒调用的 `start_wall=true`：A* 不检查初始节点是否 wall，允许从 blocked
pin 或预留点出发，而 field 不给 wall 节点赋值，所以还必须显式排除 wall start。
两次失败都只有 8 次 route 后 layout-unsat，不得作为收益；修正后必须重新得到
完整 48 次 route 与 ok 候选。

## 文件域与负例

只改 `src/boardwise/engines/router.py` 与
`tests/test_201f_admissible_heuristic.py`，任务书另存本文件。

- 构造 goal 被四壁围住、start 在外的完整小 lattice：field 非 None 且
  不含 start；断言 route=None，并用 spy 证明 `_step_free` 零调用（正向
  A* 未启动）。该测试在原实现必须红，不能写恒绿见证。
- 保留普通可達路径逐点断言，证明不误拒；现有 field=None、multi-goal、
  成本 parity、无实例 `_fields` 缓存等合同不变。
- 跑 201F、112、116、router 邻域与 owner/layer；不全量、不真机。
- 主代理至少两项独立变异：移除快速拒绝必须新测试红；把条件误写成
  `field is None` 必须被可达性反例抓住。cp+SHA 恢复。
- 改后重跑 `.tmp_perf_route_probe.py`，比较六条不可达调用的时长、
  总 route 时间、48 条 path/None 结果和 test 通过情况；不改探针输入。

零 git 写、零删除、零推送。全量留到集成点，不为本次优化再陪跑 50 分钟。


## 验收记录（2026-11-25）

最终 guard 同时要求：field 非 None、start 与全部 goal 在 bounds、start 非 wall、
start 不在 field。`field=None` 的 Manhattan 回退与 `start==goal` 提前成功不变。

- 最终同一探针：`wall_seconds=85.6067`，`route_calls=48`，`route_seconds=38.1032`，
  `field_seconds=25.4392`，正向搜索=12.6640，`error=null`。
- 改前：`wall_seconds=501.3061`，`route_seconds=453.1239`，
  `field_seconds=27.4821`，正向搜索=425.6419。48 条 `(start, goal, targets, result)`
  的结果多重集与改后**完全相等**，无新增、无缺失。
- 六条原不可达调用：80.970/77.442/73.888/65.969/58.780/55.363 秒，
  现均为约 0.0013–0.0022 秒。减少的是已证明不可达后的全页搜索，不是变体、
  测试、检查或布线质量。
- 前两版 guard 均先被真实探针拒收：未考虑界外 start、未考虑 wall start；
  两次都只有 8 次 route 后 layout-unsat，未当作性能收益。最终版重新得到完整
  48 次调用与 ok 候选。测试增加界外 start、outside target、blocked start 三类反例。
- 最终聚焦 **119 passed in 107.25s**。主代理变异：去 guard **1 failed**
  （2196 step probes）、误写 `field is None` **18 failed**、去 wall-start 条件
  **1 failed**；子代理 bounds 变异另有 **2 failed**。均 cp+SHA-256 恢复并复绿。
- 最终 `router.py` SHA-256：
  `8ef8ae232285c5249ae7d877e6b5eae5d16a68c1dc975ae73639455eaca1aa5d`。
- 证据：`.tmp_perf_pytest/route-profile-before-600-preserved.json`、
  `.tmp_perf_pytest/route-profile.json`、`.tmp_600/`。工作区同期有其他线改动，
  未将其归入本批；最终探针的 drawcompiler 前后哈希一致。

未跑全量 pytest、Connector、DSH、Rust 或真机；未提交、未推送、未发布。
85.61 秒是单 panel 探针结果，不声称全量已降到该量级。下一次全量仍按
`--durations=50 --durations-min=1.0` 与独立 basetemp 验证，不为本批立刻陪跑。
