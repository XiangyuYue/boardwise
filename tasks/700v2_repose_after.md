# 700V2：move-block v2 离线旋转投影与 after-proof

> 状态：**离线消费者经主代理复验通过**。最终聚焦 342 passed；补修 vacated-pin 障碍缺口，
> 两项主代理变异先红并 cp+SHA 恢复。工作单、live/fake apply 和文档仍属后续批次。
> 证据：`evidence/700v2/MAIN-REVIEW.md`。不做 P5、真机、镜像或自动布局。

## ① 前因后果

用户授权先修器件旋转能力。700V 原批范围过大，实施约 53 步后停止，已落 `PlanMove`
`moveVersion:2 + to.rotation` 合同和 24 项因果测试；主代理亲看 316 行 diff 并独立复跑
`test_700v_repose + doc_claims` 为 **86 passed in 6.93s**。但 moveblock 仍按平移处理 pin、
wire、目标占位和文本，v2 尚不能生成正确 after。

700U 的 U4 `(0,-50)` 已证明只平移会短接。本批只补通用离线投影，不拿 P5 当试验场，不改
工作单、CLI 或 live apply。完成条件是：单个未镜像普通器件的 v2 计划，经现有
`build_after_proof` 得到可重算的正确 after；非法/不安全形状具名拒绝。

## ② 当前树状态

- HEAD `80d31f2`，混合未提交；其它线和 700A–U 改动禁触。
- `changeplan.py` 已为 700V 合同版 SHA `1BCA969371344E0B1572EF559BCF5CBA1B6734D775CA969901C117AB35515362`，
  本批只读复用，禁止再改。
- `moveblock.py` 仍是基线 SHA `99DF86F3BB837EA485199914AF8D998FDEA05483E6C613F5D9A21262FD963BB8`。
- 700V first-red `23 failed/1 passed`、内核最终 86 passed；700V 仅一项变异，完整能力未验收。
- `core.geometry.transform_point` 是 file 角 CCW 的唯一几何变换；本批没有 host/live 角转换。

## ③ 文件域与禁触清单

只允许：

- 修改 `src/boardwise/engines/moveblock.py` 的 v2 必要段；
- 新建 `tests/test_700v2_repose_after.py`；
- 新建/修改 `.tmp_700v2/**`、`evidence/700v2/**`，pytest 用 `.tmp_pt_700v2*`。

禁止改 changeplan/agentadjusted/cli/readability/layoutplan/connector/docs/其它 tests/700V 旧测试/
700A–U 证据/P5 输入。不得新增第二套几何模型、旋转矩阵、布局器、router、执行器、CLI 或 DSH。
禁止 git、删除/移动、自动清理临时目录、daemon/bridge/EDA/native、全量、额外代理/workflow。

## 公开切片与兼容边界

- 只消费现有 `PlanMove.move_version=2/to_rotation`（file 角）；v1 不传新参数时逐字节、几何和
  调用序不变。单个未镜像普通器件可旋转并同时平移；镜像、多器件、同角伪 v2 仍由合同拒绝。
- 新 pin = 原 pin 相对器件原点按 `to_rotation-from_rotation` 做 file CCW 旋转，再加 dx/dy。
  必须复用 `core.geometry.transform_point`，不得直接写一套新矩阵。
- v2 `plan_attachments` 只接受 `keep`；`move-with-group` 即使绕过 ChangePlan reader 直接调函数
  也拒绝。直接脚附件、受影响线 junction 继续拒绝。
- `plan_wires` 用旋转后 pin 计算 pointsAfter，障碍场不能继续把旧 group pin/body 当新位置；
  `check_target_free` 必须检查旋转后的目标 body/bbox，而非仅检查原点。
- `layout_after_move` 更新 part.rotation，按同一刚性变换投影 part-owned text 的 anchor/bbox；
  缺 anchor、镜像 part、错误版本/目标角均拒绝。`_text_differences` 不得仍只按 dx/dy 判定。
- after-proof 必须重算全页 pin 分区/wired 状态、NC、文本、未声明 T、180°、页面；proof ok
  仍不是视觉通过。

## ④ 交付物与验收

1. 新测试先在当前生产上红，且必须针对旋转因果项，不是仅缺少新字段的 TypeError。保存 first-red。
2. 非对称 pin 正例：至少覆盖 0→90、90→0、90→270，证明方向与数值；v1 同输入几何不变。
3. keep 附件正例与 move-with-group 直接函数负例；无附件 v2 也能 build+verify proof。
4. 旋转后目标 body/bbox 碰撞、旧位置不再误挡新路、新 pin 驱动导线；镜像/缺文本 anchor/
   多器件/直接脚附件/junction 均具名拒绝。
5. after 全页分区/wired 状态不变方可 ok；人为少线/错 pin/异网短接/未声明 T/180°/文字压件/
   出页分别被对应检查或 proof 拒绝。part-owned text 的旋转 anchor/bbox 逐项断言。
6. 聚焦：新测试 + 700V + 037 + 700R/S1/S2 + 700T after-proof/apply + 053B，独立 basetemp、
   `-n 6 --dist loadfile`，不跑全量。live/CLI 文档未做要明示。
7. 至少两项变异：①目标角不参与 pin/wire 投影；②part-owned text 只平移不旋转或目标 bbox
   不旋转，均须新测试先红，`cp` 恢复并核 SHA。主代理随后独立复验。
8. 证据 `evidence/700v2/`：before/after 几何、proof、first-red/聚焦/变异日志、最终 SHA 和未覆盖项。
   无 P5/native/真机时只能称离线消费者完成，不称整个旋转能力或 shared 集成完成。

## ⑤ 纪律与红线

不得改网表、NC、位号/值/网络标签、页框、阈值、文字可见性或旧断言；不得 skip/xfail。
不得用旧 group pin/body 继续挡路、只改 part.rotation 而不动 pin/text、或只让 JSON round-trip
冒充几何能力。相同拒因两轮无新证据、需要改第二文件/CLI/镜像/多器件才能继续时立即停止。
不得使用 `recompile-with-locks`、姿态梯或 P5 输入凑过。临时文件全部保留，禁止 rm/unlink。

## ⑥ 预算与交卷格式

一个新实施子代理，显式 `opencode-go/deepseek-v4.1-flash`，最多 40 步或 30 分钟。
交回 ≤2000 字：实际 diff、first-red、两个消费者之外的边界、命令→汇总行、两项变异与恢复 SHA、
proof 读数、未覆盖项。超预算/有本批红项只能交停止/未验收。主代理亲看 diff、独立变异和复跑。
