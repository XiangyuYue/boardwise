# 700V2 主代理验收：离线旋转 after-proof

## 结论

**离线消费者通过；整个旋转能力仍未完成。** 工作单、live/fake apply、文档属后续批次。
实施代理自报超过 40 步，主代理未直接转述其结论，而是亲看实现、补一个实际缺口并独立复验。

## 主代理补验出的缺口与修复

实现初版 `_redraw_field` 虽排除了旧 group origin，却仍把旧 group pin 加入 `blocked`，
与“旧位置不再挡新路”的声明不符。新增
`test_plan_wires_v2_frees_vacated_group_pins` 后，未修生产时实际 **1 failed in 0.79s**：
`(250,450)` 仍在障碍集合。修复为 v2 才传入 `vacated` 引脚集合；v1 调用参数和行为不变。
非移动器件原点仍留在障碍集合。

主代理曾把 270° 文字角列为疑似问题；重新按 `target-current` 与标准“文字随器件同角”
模型复算后不成立，未改该路径，也未把它计为缺陷。

## 独立测试与变异

初次独立聚焦：**341 passed in 6.96s**。补缺口并新增一项测试后，恢复后完整聚焦：
**342 passed in 7.04s**。测试均为 `-n 6 --dist loadfile`、独立 `.tmp_pt_700v2_main*`，未跑全量。

主代理变异，均先 `cp` 备份、测试后恢复并核 SHA：

| 变异 | 红项 | 恢复 |
|---|---|---|
| `_repose_point` 把目标角改为 0 | **5 failed / 18 passed** | SHA 回 `6FE38975B7B62358921541B7FFE01FB158F1D31545E971C4ADB4F8F308240644` |
| `_text_differences` 的旋转期望改为只平移 | **1 failed / 22 passed** | 同上 |

日志：`.tmp_700v2/main-mutations/`；额外 vacated-pin first-red 也在该目录。

## 最终 SHA

- `moveblock.py` = `6FE38975B7B62358921541B7FFE01FB158F1D31545E971C4ADB4F8F308240644`
- `test_700v2_repose_after.py` = `767ECB83201322E393A8DB726281FC6ED7EE90006D4069436422C46333B35F4A`
- `changeplan.py` 保持 `1BCA969371344E0B1572EF559BCF5CBA1B6734D775CA969901C117AB35515362`

## 已证明 / 未证明

已证明：v2 file 角旋转 pin/wire、旋转后目标 bbox、part-owned text anchor/bbox/rotation、
keep 附件、无附件 after-proof、全页 pin 分区/wired 状态和现有 hard/180° 检查。

未证明：工作单 `toRotation`、CLI raw↔file 角、live/fake apply、postcondition、保存、真机、
镜像、多器件、CBB/netflag、P5/native/视觉和全量四线。下一阶段只做这些执行边界的离线 fake。
