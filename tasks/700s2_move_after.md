# 700S2B：LayoutPlan move-after 与完整离线验收

## ① 前因后果

700R 有附件 ChangePlan 合同，700S1 能从合成 sch.geometry 规划 keep/move-with-group，
700S2A 已提供显式 `collinear_wire_overlaps`，且主代理独立验证 100 passed、两项变异先红。
当前仍缺少把已验证 ChangePlan 投影成 LayoutPlan after 的能力；P5 裸改坐标已经证明这会产生
短接、未声明 T 和文本问题。本批只补这一层及完整离线检查，不接 CLI、不开 apply、不碰真机。

## ② 当前树状态

- HEAD `80d31f2`，混合未提交；700R/700S1/700S2A 改动均保留，不得回滚。
- moveblock 当前 SHA `34DFC16B48A36B3EA84DA51A6A4AD6217CCBB1153625AFACDA9174F5E579BAA8`，
  备份 `.tmp_700s2/baseline/moveblock-700s1.py`。
- readability 当前 SHA `62B4B7CB2D77B57788C6410C534751E3FB3153F415B5AAD87C7B8210492EA87C`，
  只读复用 `collinear_wire_overlaps`，不得再改它。
- 700S1 聚焦 208 passed、700S2A 聚焦 100 passed；其它未提交文件不属本批。

## ③ 文件域与禁触清单

只许改 `src/boardwise/engines/moveblock.py`，新建
`tests/test_700s2_move_after.py` 和 `evidence/700s2/` 记录。禁止改 readability、changeplan、
cli、agentadjusted、LayoutPlan、compiler/drawlint、既有测试、docs、fixtures、P5、module-owners、
dsh/connector/Rust。不得新增第二套 LayoutPlan/netlist/executor，不得裸改坐标绕过本函数。

## 公开合同

### `layout_after_move`

```python
layout_after_move(
    before: LayoutPlan,
    plan: ChangePlan,
    *,
    wire_indices: Mapping[str, int],
    label_indices: Mapping[str, int] | None = None,
    flag_indices: Mapping[str, int] | None = None,
    pin_tips: Mapping[str, Mapping[str, tuple[float, float]]],
) -> LayoutPlan
```

- 只接受 move-block ChangePlan；输入 before 不得修改。显式映射是 id→LayoutPlan 索引的
  唯一对应关系，重复索引、越界、缺/多映射、错误 kind 都拒绝。
- 每个 PlanMove：按 `reference or part_id` 唯一解析器件，before 的 x/y/rotation 必须等于
  from；只把 x/y 改为 to，不重定姿态。
- 每个 PlanWireOp：映射 segment 的 net 与有序 points 必须逐点等于 pointsBefore（允许既有
  same_point 容差），不支持宿主点集重排/幻影对角线；用 pointsAfter 替换该段。
  受影响线上若已有 LayoutJunction，第一版具名拒绝，不猜 T 的迁移。
- 每个 PlanAttachmentOp：netlabel/netflag 分别唯一映射到 LayoutLabel/LayoutPowerSymbol，
  net、from 锚点和 rotation 必须匹配。keep 不动；move-with-group 同步平移锚点与 label bbox，
  姿态不变。
- `pin_tips` 至少覆盖每个 moved part 的 before 引脚坐标。变换前必须按坐标检查直接坐在
  moved pin 上的 LayoutPowerSymbol/LayoutLabel；没有对应 attachment op 时具名拒绝，第一版
  不支持无 wire 的直接脚附件。即使 label.part_id 为空也不能漏掉。
- moved part 所属的 LayoutText 必须随同一 delta 平移 bbox 与已有 x/y；若移动件有 text 但
  x/y 缺失，无法证明文字落点，具名拒绝。 moved part 所属 LayoutLabel 若没有对应附件 op，
  也具名拒绝，防止留下孤儿名字。
- after.route=`agent-adjusted`、route_declared=True；旧 LayoutEvidence 必须重置为 not-run，
  不得继承 before 的 pass/指标。原 before 及其 evidence 不变。

### `review_move_after`

```python
review_move_after(
    before, after, circuit, presentation, profiles, *,
    page_box=None, keepouts=(),
) -> MoveAfterReview
```

- 用既有 `derive_netlist` 分别读 before/after，比较**全页每个 pin**的分区、出现/消失以及
  wired/unwired 状态；差异逐脚具名。移动坐标本身不是差异。
- 用既有 `readability.check(after, circuit, presentation, profiles, page_box=..., keepouts=...)`
  检查 CircuitSpec 分区、NC/必需脚、未声明 T、穿体、压脚线、文本和页面约束。
- 额外调用 700S2A `collinear_wire_overlaps(after)`，合并进 hard_violations，并按 HARD_KINDS
  稳定排序。90° 无结点交叉不得被这项误报。
- `MoveAfterReview` 至少含 `plan`、`check`、`identity_differences` 和 `ok`；
  `ok = not identity_differences and check.ok`。plan 是带本次 after 证据的副本，checker 名称
  应明确为 move-after，hard 行来自真实 violations；不得写视觉通过。
- 任何读不出/映射不全/规格类型错误都具名失败，不能折成“无差异”。

## ④ 交付物与验收

使用 `tests/test_053b_readability.py` 的双电阻 profile/spec 作为复用夹具（允许 import 其
helper，不修改该文件）：

1. **keep 正例**：R1 移动 150，MID 远端标签固定；VIN 用本地 stub+旗的 move-with-group
   完整声明，不留下直接脚旗。最后水平名字载体 150 大于竖直 100，避免宿主选竖排名字。
   R1 文本随动、导线回固定锚点，before/after 分区与 wired 状态一致，review.ok=True。
2. **move-with-group 正例**：移动 R1，VIN 本地旗与直 stub 同步平移，其它 MID 线按 plan
   重画，旗 net/rotation 不变，review.ok=True。
3. before/after 的 before 对象字节不变，after route=agent-adjusted，review 前 evidence=not-run；
   review.plan 有本次 checker/hard 证据。
4. 反例至少覆盖：错误/重复/缺失映射、stale part pose、stale wire points、stale attachment
   anchor/rotation、受影响线已有 junction、moved text 缺坐标、moved label 无 op，以及
   moved pin 上无 wire 的直接旗/标签（即使 label.part_id 为空）拒绝。
5. 负控必须实际制造并检出：错误 NC 连接、wired→unwired、文本未随动、180° 回叠；
   90° 交叉不得被 collinear 项误报。
6. 指定变异至少两项：
   - 不移动 part-owned LayoutText，位置断言/文本负控必须红；
   - review 跳过 collinear_wire_overlaps，180° 负控必须红。
   另可将 stale wire points 检查去掉，映射负控必须红。cp+SHA 恢复。

聚焦：

```powershell
.venv\Scripts\python.exe -m pytest `
  tests\test_700s2_move_after.py tests\test_700s2_collinear.py `
  tests\test_700s_attachment_move_plan.py tests\test_037_moveblock.py `
  tests\test_700r_attachment_move_contract.py tests\test_053b_readability.py `
  -q -n 6 --dist loadfile --basetemp=.tmp_pt_700s2_after
```

## ⑤ 纪律与红线

零 git/restore/rm/移动删除/真机/daemon/apply/P5/全量/旧断言放宽/skip/xfail/调参/搜索梯。
不得开 apply，不得把 check.ok 写成视觉通过，不得为让正例变绿而隐藏文本、改 CircuitSpec 电气
事实或放宽 readability。无额外子代理和后台进程。

## ⑥ 预算与交卷格式

一个 coder，最多 40 步或 30 分钟。交回≤2000字，含实际文件/API、命令→汇总行、两项变异
红项和恢复 SHA、正负例与未覆盖矩阵；明确未做 CLI/执行/P5/视觉/真机。主代理独立复验。
