# M2c 的审查命令中文摘要集成

在审查线算法批结束后按 [集成锁](shared-platform.md) 单独串行验证。算法批的 [580 项定向结果](../evidence/power_m2c/core-release.json) 与 [十个原始样例](../outputs/review/power_m2c/cases/checks.json) 已冻结。`cli.py` 与任务开始时 SHA-256 一致，副本位于 `.tmp_power_m2c/before/cli.py`。

## 合同及反例

只改 `src/boardwise/cli.py` 的 `review` 调用 `_chinese_summary` 时传入的既有布尔值。已输出 `boardwise.powerReview/1` 中 `summary.multi_source` 的显式工况也要提醒读者查看供电段。`same-net` 报告当前在零条常规发现时写出“没有发现问题”，正文却同时列出入口间通路和切换断供风险。既有 `fuses` 条件保留。算法、参数、命令注册、判决、退出码、共享模型和绘制消费者冻结。回退仅反向应用这一处条件，按首轮快照逐字确认，保留外部修改。

| 范围 | 正向验证 | 负向验证 |
| --- | --- | --- |
| `.enet` 单板，普通元件，离线 | 同网无保险丝时中文首页提示另核供电，两个消费者 `review` 与 `checkup` 的供电结果一致 | 有保险丝样例的原文不变，未声明工况仍沿用旧逻辑，JSON 及两条命令退出码不变 |
| 项目及分板 | 审查层同名位号不跨板，沿用现有分板与续跑测试 | 不改变重复 PCB 拒绝与分歧库拒读合同，不推断新增格式覆盖 |
| 其他命令 | 运行 CLI 与 owner、layer、共享命名、连通和去耦邻域 | 无 CLI 表面或跨线依赖变更 |

未验证在线、真机、CBB、V3/V4 各版本及 `.eprj2`、`.eprj3` 的新增工况。历史归档对照只覆盖已有样本。复测新样例存入独立目录，不覆盖原始反例。

## 串行验证结果

无保险丝用例先失败、有保险丝对照先通过，修复后两项都通过。`cli.py` 仅一处传参改动。[十对报告差分](../evidence/power_m2c/comparison.json)忽略输入输出目录和综合报告的生成时间，只有 `same-net` 的 `review.md` 摘要一行改变。十个 `review.json` 逐字节相同，综合报告的供电段、结论与两个命令各自的退出码相同。最终 676 项定向回归通过，包含共享三邻域、模块与依赖方向、重复板和分歧库拒绝回归。实际目标和退出记录见 [L2 回执](../evidence/power_m2c/final-release.json)。
