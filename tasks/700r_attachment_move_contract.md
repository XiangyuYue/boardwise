# 700R：move-block 附件操作的可选公开合同（离线集成小批）

## ① 前因后果

P5 的直接移动在 `moveblock.plan_wires` 被 `netlabel LED_K` 具名拒绝；随后绕过它裸改 R8
LayoutPlan 坐标，实测产生多网短接、未声明 T、穿体、压脚线和旗名穿线，证据为
`evidence/p5-decision/move-r8-result.json`。用户已裁决：agent 决定局部关系，编译器只做基础
摆放、辅助接线和检查，不再扩 attachment 座位梯、姿态梯、评分器或第二套执行器。

本批只建立 **ChangePlan 能完整陈述附件去向** 的公开合同，以及旧 apply 对新合同的零写拒绝。
它不规划 P5、不生成布局、不移动真机附件。下一批才能在这个合同上实现规划/执行；本批若让
apply 静默忽略新字段，就比当前具名拒绝更危险。

## ② 当前树状态

- HEAD：`80d31f2`；主仓是混合未提交工作树，其它绘制、审查、DSH 改动均不属于本批。
- 本批因果文件相对 HEAD 无 diff：
  - `src/boardwise/core/changeplan.py` SHA-256 `642DE6F56CF7EC05262FDC135C233F3ED4E93226354E44B0860D928856534D42`
  - `src/boardwise/cli.py` SHA-256 `952F0B7B6249EB9E8A94965B3158EB6FB95AF89021F1DD85642C8C4AE4051AB7`
- 实现前备份：`.tmp_700r/baseline/`，哈希清单在同目录 `SHA256.txt`。
- `tests/test_doc_claims.py`、`docs/draw-agent-assets.md` 等有前批改动，由主代理最后处理，
  本 coder 不得读取后顺手改写。

## ③ 文件域与禁触清单

唯一允许新建/修改：

1. `src/boardwise/core/changeplan.py`；
2. `src/boardwise/cli.py`，仅限 `_cmd_edit_apply` 在 `_open_cli` 之前的新合同零写拒绝；
3. `tests/test_700r_attachment_move_contract.py`（新建）；
4. `evidence/700r/` 内本批测试/变异记录。

禁止触碰：其它生产文件、`tests/test_037_moveblock.py` 等既有测试、`tests/fixtures/`、
`outputs/011e*` / `014_*` / `015b_*` / `016_*`、`.tmp_review_line`、其它 worktree、
`docs/draw-agent-assets.md`、`docs/p5-agent-decision.md`、`tests/test_doc_claims.py`、
`AGENTS.md`、dsh-plugin、connector、Rust、P5 evidence 既有文件。它们含其它线或前批未提交
改动，碰了会混淆归属或破坏证据。不得新建第二套 plan/executor/model。

## 公开合同、调用方与回退

`PlanChange` 新增 `attachment_ops: list[PlanAttachmentOp]`，程序构造默认空列表；JSON 仅非空时
写 `change.attachmentOps`。不要复用语义为“patch-pin 要删除的附着物”的 `PlanAttachment`。

每行封闭键：

```json
{
  "moveVersion": 1,
  "primitiveId": "flag-9",
  "wireId": "wire-3",
  "kind": "netflag",
  "net": "SEC_GND",
  "action": "move-with-group",
  "from": {"x": 100, "y": 200, "rotation": 0},
  "to": {"x": 120, "y": 200}
}
```

- `moveVersion` 在 JSON 中必填，只认整数 1，bool/缺省/其它版本拒绝；程序 dataclass 可默认 1。
- `kind` 只认 `netlabel|netflag`；`action` 只认 `keep|move-with-group`。
- `primitiveId`、`wireId`、非空 `net` 都是身份事实；附件 primitiveId 不得重复；`wireId` 必须
  对应本计划一条 `wireOps`。
- `from` 必须给有限数值 x/y/rotation，`to` 只给有限数值 x/y；bool、字符串、NaN/inf 拒绝。
- `keep` 的 from/to 点必须相同；`move-with-group` 的位移必须等于 target.dx/dy，不重新定向。
- `move_block_plan(..., attachment_ops=None)` 接收可选行；builder 与 reader 对上述不变量同责。
- 仅非空附件行追加相应 pre/postcondition 文案。空行的旧计划字典、字节、pre/post 文案不变。
- 本批没有生产者。`_cmd_edit_apply` 读到非空 `attachmentOps` 时，必须在 `_open_cli` 前返回 5，
  明确说本 build 能读取但尚不能执行附件移动，零 daemon、零 bridge、零写。
- 回退：去掉可选行即恢复旧行为；不用 git restore，不用第二套执行器。

### 两个消费者与兼容矩阵 / negative control

| 维度 | 本批覆盖 | 必须不变 / 不得声称 |
|---|---|---|
| review/edit 旧计划 | component-value / patch-pin 封闭键仍拒绝 attachmentOps | finding、verdict、旧 round-trip、旧 apply 分派不变 |
| draw/move 旧计划 | move-block 空行逐字节不变；draw-module 既有测试不增加键/动作 | 不声称新计划已能 preview/apply 成功 |
| V3 / V4 | 都不上真机 | 不声称任何宿主能移动 netlabel/netflag |
| 在线 / 离线 | 仅离线 JSON 与 CLI 零 bridge 拒绝 | 离线合同不是在线能力 |
| `.epro2/.eprj2/.eprj3` | parser 未改，未覆盖 | 不声称容器兼容完成 |
| 单/多板 | 单计划纯数据；多板未覆盖 | 不改变也不宣称复验“重复 PCB 拒绝”“分歧库拒绝” |
| 普通器件 / CBB | 只有合成附件行，未覆盖 CBB | 不声称 CBB 或真实器件几何已支持 |
| 旧 connector / 新 connector | 新计划在任何 bridge 前拒绝 | UNKNOWN/NOT_IMPLEMENTED 不得被折成成功 |

## ④ 交付物与验收

- 上述 dataclass、封闭 schema、序列化/reader/builder、CLI 零写拒绝和聚焦测试。
- 正反例至少覆盖：keep/move-with-group round-trip；空行字节不变；缺版本、版本 2、bool 版本、
  未知 kind/action、空 id/net、重复 id、未知 wireId、非有限/布尔坐标、keep 位移、move 位移
  与组 delta 不同、其它 kind 携带 attachmentOps；builder 同样拒绝；apply 非空行返回 5 且
  `_open_cli` 未调用。
- 指定变异必须先红：
  1. 序列化省略非空 `attachmentOps` 或 reader 丢弃它，round-trip/identity 测试必须红；
  2. 删除 `_open_cli` 前的零写拒绝，CLI 测试必须红。
  变异只用 `cp` 备份/恢复，恢复后 SHA-256 与 `.tmp_700r/baseline/` 记录一致。
- 聚焦测试（按实际测试文件存在性执行，不缺省换全量）：

  ```powershell
  .venv\Scripts\python.exe -m pytest `
    tests\test_700r_attachment_move_contract.py `
    tests\test_037_moveblock.py tests\test_591_work_order.py `
    tests\test_agentadjusted.py tests\test_534r_attribute_moves.py `
    tests\test_owner_rules.py tests\test_layer_rules.py `
    -q -n 6 --dist loadfile --basetemp=.tmp_pt_700r
  ```

## ⑤ 纪律与红线

零 git 写、零 rm/unlink、零文件移动/删除、零真机、零 daemon、零 doc.list/geometry/netlist/render、
零 apply 真写、零全量 pytest、零 connector/dsh/Rust 套件。不得改既有断言、skip/xfail、调参数
凑过、隐藏文字、改网表或放宽旧校验。不得因测试红去改其它线文件。长命令带超时，交卷前清理
自己起的进程；本批不应起任何后台进程。

## ⑥ 预算与交卷格式

一个 coder，最多 40 步或 30 分钟，先到先停；不派额外子代理。交回不超过 2000 字，必须包含：

1. 实际改动文件与合同摘要；
2. 每条测试命令 → 汇总行原文；
3. 两项变异各自的红项原文、恢复后的 SHA-256；
4. 兼容矩阵逐项证据与未覆盖项；
5. 任何范围漂移/预算问题；若无 P5、视觉、真机，明确写“不适用/未做”，不得写能力已完成。
