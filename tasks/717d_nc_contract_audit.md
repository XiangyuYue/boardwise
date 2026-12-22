# 717D　MCU 的显式 NC 与未提及脚合同审计

## ① 前因后果

717A 整页盲读指出裸脚无法区分故意 NC 与漏画连线，717C 只关闭 R2/C5 局部贴线。准备评估 NC 叉号时发现 `CircuitSpec` 明确规定“没给连接≠NC”，而 717A–C 把 52 个未提及脚写成了 NC。必须先纠偏，不能为让图好看而伪造 52 条设计意图。

## ② 当前树状态

HEAD `60e2276da096f942b0f9ff71919ce5f0c52eb73c`，混合未提交树。717C 生产 SHA `87CEFEB8DF891257CE8379C8F957E7A0DD4E5076CDBDADD8C492837083199A2A`，MCU 28 个已接脚、52 个未提及脚。原 `circuit.json` 的 `nc` 为 null，CircuitSpec.nc=0。

## ③ 文件域与禁触清单

只新建本任务书、`evidence/717d_draw/` 与 `.tmp_717d_draw/`；在三份旧证据目录各新增一份 ERRATUM，不改旧报告、JSON、图片、脚本或 manifest。主代理更新当前 docs/任务结果与声明钉。禁止生产/core/CLI 改动、真机、bridge、daemon、git 写、删除和全量。

## ④ 交付物与验收

- 用生产 CircuitSpec/LayoutPlan/readability/svgpreview 实测显式 NC、未提及脚、计划字段和预览参数。
- 固化 `explicit_nc_count=0`、`unmentioned_count=52`，列全 52 脚，断言没有任何脚可同时称为显式 NC。
- 对 717A–C 的旧 `nc_count` 字段出勘误，旧文件和哈希不改；当前文档改用“未提及脚”。
- 声明钉防止再次把 unmentioned 当 NC；不渲染假叉号，不宣称视觉通过。

## ⑤ 纪律与红线

不得从“未接线”推断设计者的 NC 意图，不得隐藏裸脚或补伪造 nc[]，不得为打叉而绕开 shared model/CLI 集成锁。

## ⑥ 预算与交卷格式

主代理最多 25 步或 20 分钟，无需子代理。报告实际命令、合同读数、勘误路径、文档钉与下一步最小集成动作。

## 结果（2026-12-16）

**显式 NC=0，52 为未提及脚；未打叉、未改生产。** LayoutPlan 无 NC 字段，write_preview 无 NC 参数，drawapply 无 NO_CONNECT 写入。717A–C 各新增 ERRATUM，当前文档与声明钉改用 unmentioned。下一步先取得显式设计意图，再走 shared model/CLI 集成锁。见 `evidence/717d_draw/REPORT.md`。
