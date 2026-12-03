# 700S1：move-block 附件清单与受守卫导线规划（离线）

## ① 前因后果

700R 已提供 `PlanAttachmentOp / attachmentOps` 数据合同和 apply 前置零写拒绝，但没有任何
生产者。当前 `moveblock.plan_wires` 仍在遇到 label/netflag 时一律拒绝；直接改 LayoutPlan
已经在 P5 R8 探针产生短接和未声明 T。用户要求继续，但不许新增布局器、路由梯、评分器或
第二执行器。

侦察确认完整 after 必须走 `readability + LayoutPlan`：`drawlint` 缺 after render 时文本闸
不完整，也不能替代 CircuitSpec 逐脚/NC、未声明 T 和 180° 检查。为控制批次，本批只做
**700S1：从合成 sch.geometry 生成附件决定并规划导线**；700S2 才做 LayoutPlan after 与
完整检查。最终验收不减少，700R 的 apply 零写拒绝不变。

## ② 当前树状态

- HEAD `80d31f2`，混合未提交树；700R 的 changeplan/cli/测试/文档改动属于前批，不得改写。
- 本批唯一生产目标 `src/boardwise/engines/moveblock.py` 相对 HEAD 无 diff，SHA-256
  `1E870C83066BED6DC7694BF0B5BB6625544C743148527EB137D8B3C1CCDB988C`，已备份到
  `.tmp_700s/baseline/moveblock.py`。
- `changeplan.py` 当前 SHA `6322C16F…FAE69`，cli 当前 SHA `407B4309…FE8B`，只读复用。
- 基线 `tests/test_037_moveblock.py + tests/test_700r_attachment_move_contract.py`：
  **96 passed in 3.08s**，日志 `.tmp_700s/baseline/pytest.txt`。
- 其它未提交绘制、审查、DSH 文件均非本批。

## ③ 文件域与禁触清单

唯一允许：

1. `src/boardwise/engines/moveblock.py`；
2. 新建 `tests/test_700s_attachment_move_plan.py`；
3. `evidence/700s/` 的本批记录。

禁止修改 `core/changeplan.py`、`cli.py`、`agentadjusted.py`、既有 `test_037_moveblock.py`、
700R 测试、LayoutPlan/readability/drawlint、docs、fixtures、P5 evidence、module-owners、
dsh/connector/Rust、其它 worktree。禁止第二套 geometry/netlist/executor，禁止裸改 LayoutPlan。
本批没有 CLI 新参数，也没有 DSH 工具面变化。

## 公开 API 与两种形状

新增离线 API（名称可保持一致，签名不得弱化守卫）：

```python
plan_attachments(
    geometry, group, pins, dx, dy, decisions, *, page_pins=None,
) -> list[PlanAttachmentOp]
```

- `pins` 仍是 move group 的 designator→pin→point；`decisions` 是
  `{attachmentPrimitiveId: "keep"|"move-with-group"}`，agent 不直接给附件坐标。
- 输出复用 700R `PlanAttachmentOp`，包含真实 primitiveId/wireId/kind/net/action/from/to/
  rotation/moveVersion=1。
- `plan_wires` 增加**可选、keyword-only** `attachment_ops=None` 与 `page_pins=None`。不传时
  旧行为和旧拒因逐字保持。传入时必须先按当前 geometry、group、pins 和 ops 中的 action
  重新计算期望附件行并逐项相等验证；调用者手造 ops 也不能绕过拓扑、身份和完整覆盖检查。

只支持：

### keep

- 受影响的是一条 boundary wire（恰好一个 group pin），且该 wire 只有**一个**已知附件；
- 附件必须位于 `plan_wires` 选中的原始 far endpoint，不得在 group pin、bend 或 T 上；
- 附件不移动，from==to、rotation 不变；重画后的终点必须仍是这个固定点。

### move-with-group

- 只接受**一条直线 stub 的点表恰好两点**：一端是唯一 group pin，另一端是唯一附件；
- 不得有其它 group/non-group pin、bend、T 或第二个附件；不得是 internal wire；
- 调用者必须提供 `page_pins`，覆盖页面所有普通 part（sheet/netflag 不算 part），以证明
  没有非移动引脚落在这段 stub 上；缺任何一个普通 part 的 pin 数据就具名拒绝；
- 附件、stub 两端和 group part 使用同一 dx/dy，姿态不变；不得调用搜索梯寻找其它位置。

以下均拒绝：决策缺失/多余/未知 id/未知 action；附件无稳定 id/net/wire 身份；一线多附件；
internal wire 携带附件；keep 不在 far endpoint；move stub 有点表重排/重复/弯折、其它引脚、
page_pins 覆盖不全；其它 component origin/未知附着仍走原拒绝。不得为通过测试放宽这些条件。

## ④ 交付物与验收

- 新 API、plan_wires 可选附件路径和合成 geometry 测试；不改变 700R apply 守卫。
- 正例至少：
  1. 固定远端 netlabel `keep`，op from==to，重画终点保持原锚点；
  2. 局部 netflag `move-with-group`，op 与 stub 两端都按 delta 平移，rotation/net 不变；
  3. 两类 ops + wires 可交给既有 `move_block_plan` 并 JSON round-trip；700R apply 仍拒绝。
- 反例逐项覆盖上述所有拒绝，特别是**手造一个表面合法 ops 试图绕过 move stub 的其它引脚/
  T/缺 page_pins**，plan_wires 也必须拒绝，不能只测 plan_attachments。
- 旧 037 无 ops 行为与原拒因不变；不修改旧测试。
- 指定变异至少两项且先红：
  1. 缺失/额外附件决策不再拒绝；
  2. move-with-group 的导线仍接旧 far point 而非移动后的附件锚点。
  可加第三项：page_pins 覆盖检查被跳过。变异用 cp 备份/恢复并核 SHA-256。
- 聚焦测试：

  ```powershell
  .venv\Scripts\python.exe -m pytest `
    tests\test_700s_attachment_move_plan.py tests\test_037_moveblock.py `
    tests\test_700r_attachment_move_contract.py tests\test_591_work_order.py `
    tests\test_agentadjusted.py -q -n 6 --dist loadfile --basetemp=.tmp_pt_700s
  ```

## ⑤ 纪律与红线

零 git 写/restore、零 rm/unlink/移动删除、零真机/daemon/doc.list/geometry/netlist/render/apply、
零 P5 变体、零全量、零改旧断言/skip/xfail、零调参凑过、零新增路由/姿态/评分搜索。
不得改 700R 合同或打开 apply，不得拿本批 green 宣称 after 全页几何/逐脚/视觉通过。
长命令带超时，不起后台进程，不派额外子代理。

## ⑥ 预算与交卷格式

一个 coder，最多 40 步或 30 分钟，先到先停。交回≤2000字，必须含：实际文件与 API；
命令→汇总行原文；两项变异红项原文与恢复 SHA；旧行为/新行为/未覆盖矩阵；明确未做
LayoutPlan after、完整逐脚/NC、P5、视觉、真机和 apply。主代理将独立审 diff、复测和变异。
