# 700AB：v2 netlabel `move-to` 附件目标合同

> 状态：在途。只做 netlabel 指定目标移动，不支持 netflag、镜像、多器件、P5 或真机。

## ① 前因后果

700AA 证明 U4 旋转后 REF/CATHODE 同 x 相距 10，竖直进 REF 会穿 CATHODE；固定 LED_K 标签又
限制水平路径。700Z 已允许 agent 显式 wirePaths，但 `PlanAttachmentOp` 只有 keep/move-with-group，
不能让 agent 把 LED_K 标签平移到安全锚点。用户已明确“网络标签不能删”，本次是**移动而非删除**，
并保持网名、id、rotation 与电气身份。

本批新增严格 `move-to`：仅 v2 的 netlabel，目标由 agent 显式给出并经过 after-proof/回读，
不允许 netflag、隐式坐标或自由隐藏。先完成合成合同，再另批用于 P5。

## ② 当前树状态

- HEAD `80d31f2`，混合未提交；其它线/701A/install-skill hunk 保留。
- `changeplan.py=1BCA969371344E0B1572EF559BCF5CBA1B6734D775CA969901C117AB35515362`、
  `moveblock.py=06AB730106ADE4A53BE1DD5C35B2E53A8914132F8C54DAFC9710D939EBBF640A`、
  `agentadjusted.py=1A942CF11FD55D1554B9AE6BAC5CB830024DE1F0C6966CA4478ABE9F5BDE4E86`、
  `cli.py=DD0A92E276FB07433B7E2A11043DD4ADDE22334DF5460F1DB470A58B7D353840`。
- 700Z 已验收：显式路径逐点不改写、after-proof、fake apply。v1/keep/move-with-group 旧行为必须不变。
- 备份 `.tmp_700ab/baseline/`；700AA 失败现场只作诊断，不改输入。

## ③ 文件域与禁触清单

只允许：`src/boardwise/core/changeplan.py` 的附件行合同；
`src/boardwise/engines/moveblock.py` 的规划/after/postcondition；
`src/boardwise/engines/agentadjusted.py` 的 `attachmentTargets` 工作单校验；
`src/boardwise/cli.py` 的 move plan/apply 必要段；新建 `tests/test_700ab_attachment_move_to.py`；
`.tmp_700ab/**`、`evidence/700ab/**`、`.tmp_pt_700ab*`。
禁止 addcomponent/readability/其它生产/旧 tests/docs/P5/700A–AA 证据/connector/dsh/Rust。
禁止 git、删除/移动、自动清理、daemon/bridge/EDA/native、全量、额外代理/workflow。

## 公开合同与 negative control

- `PlanAttachmentOp.action` 新增 `move-to`，`moveVersion=2`；仅 netlabel，to_at 为有限、5 网格、
  不同于 from 的目标，from_rotation 不变。缺目标/同点/netflag/未知版本/action/多器件 repose 均拒绝。
- 工作单 `attachmentTargets={primitiveId:[x,y]}` 与 attachmentDecisions 中该 id=`move-to` 一一对应；
  必须有 afterInput+toRotation。旧无该键文档字节不变，keep/move-with-group 旧校验不变。
- plan_attachments 重算期望行，plan_wires 将新目标作为 far endpoint；move-to 不得用于 internal wire、
  wire-attr、直接脚附件或 junction。layout_after_move 平移 label anchor 与 bbox；apply 写 netlabel
  到目标并按 id/net/to/rotation 回读。check_target_free 检查附件目标占用。
- move-to 可与 wirePaths 同用，终点必须等于附件新目标；兄弟 T/180° 与完整 after-proof 不能绕过。

## ④ 交付物与验收

1. 先红：旧合同无 move-to/attachmentTargets，非法版本/action/netflag/同点/非网格/缺 target 均拒绝。
2. 正例：合成 v2 页 netlabel 从原 far endpoint 移到合法目标，ChangePlan round-trip、layout_after_move
   label+bbox、plan_wires 终点和 after-proof 全一致；显式 wirePaths 可接入新目标。
3. fake apply：仅 netlabel 收到 modify_primitive 的 to_at，回读同 id/net/to/rotation；错误目标、
   缺 proof、消失/重复/额外附件、错误网名均不保存。netflag move-to 开桥前拒绝。
4. 聚焦：新测试 + 700Z + 700V3A/V3/V2/V + 037 + 700R/S1/S2/T + 053B + agentadjusted + 591 +
   540 CLI + owner/layer + doc-claims，独立 basetemp、`-n 6 --dist loadfile`，不跑全量。
5. 两项变异：①move-to 未写入 label/apply；②move-to 终点或 after 校验被绕过，均先红后 cp+SHA 恢复。
   主代理独立复验。
6. 证据 `evidence/700ab/`：合同、first-red、plan/proof/fake、聚焦/变异日志、最终 SHA、未覆盖项。
   文档与 P5 应用属后续小批，本批不称 P5 或发布完成。

## ⑤ 纪律与红线

不得删除/隐藏标签、改网名/id/rotation、改网表/页框/阈值、旧断言或 connector；不得 skip/xfail。
不得让 move-to 变成隐式布局搜索、把目标当任意安全证明、或把 proof ok 当视觉通过。
相同拒因两轮无新证据、需要 netflag/镜像/第二执行器才能继续时停止。临时文件全部保留。

## ⑥ 预算与交卷格式

一个实施子代理，显式 `opencode-go/deepseek-v4.1-flash`，最多 30 步或 25 分钟。
交回 ≤1800 字：diff、first-red、命令→汇总行、proof/fake、两变异恢复 SHA、未覆盖项。
超预算或有本批红项只能停止/未验收。主代理亲看 diff、独立变异和复跑。
