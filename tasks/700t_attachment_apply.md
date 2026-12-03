# 700T2：有效 after-proof 的附件 move apply（先 fake，后主代理真机）

## ① 前因后果

700T1 已让工作单/live planner 生成 attachmentOps 和可重算 after-proof，主代理聚焦
265 passed、两项变异先红并恢复。当前 `_cmd_edit_apply` 仍对所有附件计划返回 5。
本批只在该 proof 有效时接通**既有** `_edit_apply_move_flow`，不新增 executor/CLI 参数，
不更改旧无附件行为。coder 只做 fake；真机由主代理在 fake 全绿后按已授权范围单独执行。

## ② 当前树状态

- HEAD `80d31f2`，混合未提交；700R/700S1/700S2/700T1 文件保留。
- cli 当前 SHA `F17ABE03758DE94EFFEF52F5B91D580BBA3FDF76DF04CD2D65EE9CF786419647`，
  moveblock `434DE5217A86523FB629422F4DBCE4439FF08560BE49EBB0E966629EE1356A6F`，
  agentadjusted `8FF4467F7365B64F303E3D67CFE334CABCBDD535DCBA06DD0398CD703EB36200`。
- 备份 `.tmp_700t/baseline/cli-700t1.py` 与 `moveblock-700s2.py`。
- 700T1 主代理最终 **265 passed**；其它未提交改动不属本批。

## ③ 文件域与禁触清单

只许改 `src/boardwise/cli.py` 的 move apply 必要段、`src/boardwise/engines/moveblock.py`
的附件 pre/postcondition 必要段，新建 `tests/test_700t_attachment_apply.py` 和
`evidence/700t/`。禁止改 agentadjusted/readability/changeplan/commands/draw.py/CLI 合同/
旧测试/docs/fixtures/P5/dsh/connector/Rust。不得新增第二套执行器，不得真机/daemon。

## 执行合同

### 开桥前 proof 闸

- 将 700R 的“所有附件计划拒绝”替换为：附件计划必须有 `<plan>.with_suffix('.after.json')`，
  读取 JSON 并调 `agentadjusted.verify_after_proof`。缺失/坏 JSON/篡改/review 不 ok/页不符
  仍在 `_open_cli` 前 exit5；缺 proof 的错误文案保留 cannot execute、nothing was opened、
  readable 等 700R 关键表述，旧测试不为了新能力改弱。
- 无附件计划不读 sidecar，旧调用序/JSON/退出码不变。

### 附件前置条件与目标

- 复用 `moveblock.attachments` 按 primitiveId 读取：每个 op 必须存在，kind/net/from 锚点/
  rotation 与计划一致，并且 from 点仍位于 op.wireId 的报告点中；任何不符在写前拒绝。
- keep 不做附件写；move-with-group 使用既有 `sch.modify_primitive` 原位移动，禁止删除重建。
- move 目标必须经现有 occupied/bbox 检查，排除 group 与该附件自身旧位置；被其他件、附件、
  导线点或 bbox 占用时具名拒绝。不能用 after-proof 代替当前 live 页面复检。

### 写序、回读与范围

1. 既有 page/pose/wire stale 检查后，先移动 parts；
2. 删除计划 wireOps；
3. 逐个 move-with-group 附件原位移动；失败先回读，未证明未落地不得盲目重试；
4. 正交重画 wires；
5. geometry+netlist 独立回读。

`moveblock.postcondition_problems` 在非空 attachmentOps 时 additionally 要求：

- 附件 id 仍存在，kind/net/rotation 不变，位置==to；
- to 点必须有一条相应 net 的新导线端点（keep 的固定远端与 move 的 stub 都检查）；
- 旧 wireOps 消失、parts/ports/netlist identity 等旧腿不变。

范围守卫在非空附件计划时同时比较 before/after 附件 id：任何意外消失或新增都失败且不保存；
op id 原位移动不应改变 id。无附件旧计划报告字段保持不变。`report.attachmentOps` 只在非空
计划增加，逐行记录 from/to/action/ok；最终摘要在非空时才增加附件计数。

### 验收失败

- 附件 stale/目标占用/写失败/回读不符/网表差异/范围差异均不得保存；
- already_applied 必须同时满足 parts、attachments、wires 和 netlist，零写；
- 缺 proof/无效 proof 永远零 bridge。视觉验收不属于 apply exit0，真机后另跑 lint/render。

## ④ 交付物与 fake 验收

使用 700T1 LIVE_PAGE 与 700S2 after-input：VIN netflag move-with-group、MID netlabel keep。
至少覆盖：

1. 有效 proof 的成功 apply：part/wire/flag 写序正确，MID 不被 modify，geometry/netlist
   相同，保存一次，报告含两行附件与范围；
2. 缺失/篡改 proof 零 bridge；stale flag 零写；move 目标占用零写；
3. 附件写失败不保存（按 fake 能证明的状态给 exit2/3）；网表改变不保存；
4. 附件消失/意外新增不保存；already_applied 零写；无附件旧计划字节/调用序不变。
5. 指定变异至少两项：
   - 删除附件 postcondition，错位置/错 net/缺附件用例先红；
   - 范围守卫不比较附件 id，消失/新增用例先红。
   cp+SHA 恢复。

聚焦：

```powershell
.venv\Scripts\python.exe -m pytest `
  tests\test_700t_attachment_apply.py tests\test_700t_after_proof.py `
  tests\test_037_moveblock.py tests\test_700r_attachment_move_contract.py `
  tests\test_591_work_order.py tests\test_700s2_move_after.py `
  -q -n 6 --dist loadfile --basetemp=.tmp_pt_700t_apply
```

## ⑤ 纪律与红线

coder 零 git/rm/移动删除/真机/daemon/doc.list/geometry/netlist/render/apply/P5/全量/
旧断言放宽/skip/xfail/调参/搜索梯/额外代理。不得用 proof 代替 live guard，不得删除重建附件，
不得隐藏文本或改网表。主代理后续真机仅 `test V4` 新建 `700S_ATTACHMENT`，既有页不碰。

## ⑥ 预算与交卷格式

一个 coder，最多 40 步或 30 分钟。交回≤2000字，含文件、命令→汇总行、两项变异红项和
恢复 SHA、写序/回读/范围/旧兼容矩阵；明确未做真机/P5/视觉。主代理独立复验后才上真机。
