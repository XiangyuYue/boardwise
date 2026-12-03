# 700T4：netflag move-with-group 的受守卫替换

## ① 前因后果

700T3 fake 197 passed 后，真实 `edit apply` 证明 netflag **不能**用
`sch.modify_primitive`：宿主返回「仅当器件类型为元件时允许使用该函数进行修改」。
R11 已移动、VIN/MID 旧线已删、VIN 旗未动，未保存。主代理已用受支持动作恢复 R11
和两线，回读 geometry/netlist 回到移动前分区；新线/ATTR id 也已变化。

因此 netflag move-with-group 必须走 `delete_primitives + place_power`，不能再声称原 id
原位移动。keep 仍保留原 id。唯一替换必须与 wire-attr 一样可证明，不得任意换 id。
coder 只做 fake，主代理修复后才重新 plan/apply。

## ② 当前树状态

- HEAD `80d31f2`，混合未提交；700T3 及主代理宿主修正已保留。
- cli SHA `7D6B4DEE91396940057E1DD598F5C8DFE0788B72232C248DFBABA6F1B320DBA4`；
  moveblock `308B930F0BE3BD1C558284D602CB1F19D12A909FC052E833BF4142CC248B89A8`。
- 回滚页 `b774a536f921bb97` 的基线在 `evidence/700t/live/geometry-before-move-v2.json`。
- 700T2/T3 coder 均曾超 40 步，本批必须自报步数并停在预算内。

## ③ 文件域与禁触清单

只许改 `src/boardwise/cli.py`、`src/boardwise/engines/moveblock.py` 的 netflag 必要段，
以及 `tests/test_700t_attachment_apply.py`、`tests/test_700t_v4_wire_attr.py` 的宿主语义
回归；可新建 `tests/test_700t_netflag_replacement.py` 和 `evidence/700t/`。禁止改
agentadjusted/readability/changeplan/commands/旧无关测试/docs/fixtures/P5/dsh/connector/Rust/
真机/daemon。不得第二套执行器，不得再调用 netflag modify_primitive。

## 执行合同

### 写入

- netflag move-with-group：`sch.delete_primitives([oldId])`，确认 oldId 在 deleted 中，
  然后 `sch.place_power(kind=addcomponent.power_flag_kind(net), net, x=to.x, y=to.y,
  rotation=from_rotation, mirror=false, pageUuid)`。非 rail、删除失败、放置失败/无 uuid/
  回读不符均不保存。记录 replacementId；禁止删除重建普通 part，禁止删除重建 netlabel primitive。
- keep netflag 不写，仍要求原 id；wire-attr 的既有 replacement 路径不变。

### 后置与范围

- 新增 netflag replacement 判定：op.wireId 对应的新导线 points_after 匹配（允许二端整体
  反向），唯一同 kind/net/to/from_rotation 的 netflag，且 to 是该新导线端点。
  `postcondition_problems` 对 move-with-group 允许这一唯一新 id；keep 仍要求原 id。
- range 同时允许本计划 netflag replacement 和既有 wire-attr replacement，report 同样记录
  from/to/kind/net/at/action。其它 netflag 换 id、错 net/to/rotation、多候选、额外增删仍失败。
- already_applied 的重复运行必须能通过 replacement 判定，零写。

### 兼容与 negative control

- 更新旧 fake：netflag 的合法 after 不再强制同 id，写序含 delete old flag + place_power。
  这不是放宽：保留并新增“错位置/错网名/多候选/额外附件仍拒绝”的反例。
- 无附件旧 plan 的字段/调用序不变；普通 part 仍 modify_primitive；wire-attr replacement
  仍按原规则。

## ④ 交付物与验收

至少覆盖：

1. VIN netflag delete+place_power 成功，replacementId、回读和 range 合法，保存一次；
2. already_applied 使用 replacement 后零写；
3. 删除失败、非 rail、place_power 失败/无 uuid/after 不符均不保存；
4. 错位置、错 net、错 rotation、多候选、额外 netflag 仍失败；
5. keep netflag 换 id 仍失败；wire-attr replacement 不回归；
6. 至少两项变异：netflag 任意 replacement 被接受（错位置/多候选先红）；range 不区分
   计划替换与额外 netflag（额外项先红）。cp+SHA 恢复。

聚焦：

```powershell
.venv\Scripts\python.exe -m pytest `
  tests\test_700t_netflag_replacement.py tests\test_700t_v4_wire_attr.py `
  tests\test_700t_attachment_apply.py tests\test_700t_after_proof.py `
  tests\test_037_moveblock.py tests\test_700s2_move_after.py `
  -q -n 6 --dist loadfile --basetemp=.tmp_pt_700t_netflag
```

## ⑤ 纪律与红线

coder 零 git/rm/unlink/移动删除/真机/daemon/apply/P5/全量/旧断言放宽/skip/xfail/调参/
额外代理。不得把 delete+place_power 写成原 id 原位移动，不得任意接受换 id，不得改网名/
隐藏文字/绕过 proof 或 live guard。主代理在 fake 全绿后才重新生成 live plan。

## ⑥ 预算与交卷格式

一个 coder，最多 40 步或 30 分钟，必须自报实际步数。交回≤2000字，含文件、命令→汇总行、
变异红项与恢复 SHA、写序/replacement/范围/旧兼容矩阵；明确未做真机/P5/视觉。主代理独立复验。
