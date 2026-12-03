# 700T3：V4 wire-carried Name ATTR 的 keep 语义

## ① 前因后果

700T2 fake 已为 230 passed，但首次真实 `test V4` 读数证明旧 fake 少了一类宿主形状：
VIN/GND 导线 Net=""，MID 不是 far-end netlabel primitive，而是
`PrimitiveType=Attribute, Key=Name, Value=MID, ParentPrimitiveId=<wire>, X=300,Y=300`。
删线会删旧 ATTR，重画带网名的线会生成新 ATTR id。当前 700S1 keep 只收 far endpoint，
700T2 postcondition/range 又要求所有附件 id 不变，因此 live planner 无法安全继续。

本批只补这一类 **wire-carried Name ATTR**：保留网名与文字位置，允许该 ATTR 随 wire
重建而换 id；netflag 仍必须原 id 原位移动。旧 netlabel primitive 的 far-end keep 语义不变。
fake 全绿前不得再次 `edit apply`。

## ② 当前树状态

- HEAD `80d31f2`，混合未提交；700T1/T2 已验收 230 passed。
- moveblock 当前 `8F1999A5581E40259242FBF6EE1ACC30030C525F299A3D6F336C8F1BB6EBBC2F`，
  cli `B2744C40EE3784A2992F9D762E622C4EC79D8360A25C2D71D46F83C242177644`，
  agentadjusted `8FF4467F7365B64F303E3D67CFE334CABCBDD535DCBA06DD0398CD703EB36200`。
- 真机页 `b774a536f921bb97`（宿主名 P9，证据别名 700S_ATTACHMENT）已落 R11/R12、
  三网与两旗，未做 move。真实 geometry 在 `evidence/700t/live/geometry-before-move.json`。
- 其它未提交改动不属本批。

## ③ 文件域与禁触清单

只许改 `src/boardwise/engines/moveblock.py`、`src/boardwise/cli.py` 的附件必要段，新建
`tests/test_700t_v4_wire_attr.py` 和 `evidence/700t/`。禁止 agentadjusted/readability/
changeplan/commands/draw.py/旧测试/docs/fixtures/P5/dsh/connector/Rust/真机/daemon。
不得另造 V4 网表模型或第二执行器，不得把文字 X/Y 硬当 far-end 连接锚点。

## 公开合同

### 识别与规划

- `Attachment` 增加可选 `parent_id` 与 `carrier`（默认不改变旧构造）：V4
  `PrimitiveType=Attribute + Key=Name + ParentPrimitiveId` 为 `carrier="wire-attr"`；
  net 从 Value 读取。旧 netlabel primitive 仍从 Net/Text 读取，carrier 默认空/primitive。
- wire-attr 的所属 wire 由 ParentPrimitiveId 证明；`plan_attachments` 不再要求它出现在
  wire 报告点集中。keep 允许文字在导线的实际 drawn run 上（用现有 drawn-segment 解读，
  禁用幻影对角线），不要求 far endpoint；仍是 boundary、单附件、无 T/未知附着。
- wire-attr 的 move-with-group 第一版具名拒绝；本批只实现 keep。旧 primitive keep/move
  路径和拒因不变。
- VIN/GND 无名导线按 `segment.net=""` 进入计划，旗标/ATTR 名才是网名；不得强行给导线命名。

### 前置、写序与回读

- 前置按原 ATTR id 核 kind/net/from/rotation，并要求 ParentPrimitiveId==wireId、文字在
  该 wire 的 drawn run 上；缺父级/多候选/stale 零写。
- 删除旧 wire 后，用带原 net 的 `sch.place_wire` 重画。宿主生成的新 Name ATTR 允许换 id；
  若文字不在 op.to_at，先用 `sch.list_attributes(parent)` 找唯一 Key=Name/Value=net 的可见
  候选，再走 `sch.move_attribute` 带 pageUuid/parent/id/expectedKey/expectedValue/x/y。
  多候选、找不到、applied=false、after 不符都失败不保存。
- `postcondition_problems`：wire-attr keep 不强制旧 id，要求**唯一**同 kind/net/to/rotation
  的 ATTR，且 to 在相应 net 导线 drawn run 上；primitive netlabel 仍需原 id，netflag 仍需原 id
  与线端点。不得放宽 netflag 或旧 primitive。
- range 只对**本计划 wire-attr**允许“旧 id→同 net/to 的新 id”替换；其它附件 id 集合必须
  不变。任何额外消失/新增/同名多候选仍失败。report 记录 replacement（若发生），不冒称原 id。

### after-proof

after-input 的 LayoutLabel 使用文字实际坐标和 bbox；逻辑 keep 仍由 after proof 重算。
beforeLayout 的 VIN/GND segment.net 可为空，live WireMove.net 必须与其一致。proof 不替代
live parent/ATTR/范围回读。

## ④ 交付物与 fake 验收

以真实读数的最小脱敏形状（R11/R12、VIN flag、MID Name ATTR）为夹具：

1. plan_attachments 接受中心文字的 keep；wire-attr move-with-group 拒绝；旧 primitive keep
   仍要求 far endpoint。
2. apply 成功：R11/part 与 VIN flag 原 id 移动、旧 wire 删除、新 wire 生成、MID 新 ATTR id
   位置不符时经 list+move_attribute 恢复；range 允许该 replacement，保存一次。
3. 新 ATTR 已在目标位置时零 move_attribute；多候选/applied=false/after 不符不保存。
4. 原 primitive netlabel 消失仍失败；额外 Name ATTR 出现仍 range 失败；netflag 换 id 仍失败。
5. after-proof 用无名 VIN/GND 与文字中心 MID 可重算；proof 篡改仍开桥前拒绝。
6. 至少两项变异：range 接受任意 netlabel 换 id（非计划/不同位置必须红）；postcondition
   不要求唯一 wire-attr（重复候选必须红）。cp+SHA 恢复。

聚焦：

```powershell
.venv\Scripts\python.exe -m pytest `
  tests\test_700t_v4_wire_attr.py tests\test_700t_attachment_apply.py `
  tests\test_700t_after_proof.py tests\test_037_moveblock.py `
  tests\test_700s_attachment_move_plan.py tests\test_700s2_move_after.py `
  -q -n 6 --dist loadfile --basetemp=.tmp_pt_700t_v4attr
```

## ⑤ 纪律与红线

coder 零 git/rm/unlink/移动删除/真机/daemon/apply/P5/全量/旧断言放宽/skip/xfail/调参/
额外代理。不得为成功改网名、隐藏文字、放宽 netflag/netlabel 旧规则或用 after-proof 代替
live guard。主代理在 fake 全绿后才继续同一 test V4 页。

## ⑥ 预算与交卷格式

一个 coder，最多 40 步或 30 分钟，必须自报实际步数。交回≤2000字，含文件、命令→汇总行、
变异红项与恢复 SHA、替换身份/写序/范围/旧兼容矩阵；明确未做真机/P5/视觉。主代理独立复验。
