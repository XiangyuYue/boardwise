# 715B — LDO 别名与既有同名电源脚的同网边界

## 结论

本批只补回归，**生产未改**。`ldo.py` 保持 SHA `1d65a5389dc2213c25dbe0bb53059160a88b17ede1f7bc16f987dbaa55267ae0`。同网重复脚按一个节点处理，异网冲突拒绝不变；不扩展为任意 LDO、视觉或真机能力。

## 实测覆盖

`tests/test_715a_ldo_supply_aliases.py` 新增两条真实 compile：

| 组合 | 候选 | 已接脚 | 导体 | hard/grammar | 关键证据 |
|---|---:|---:|---:|---|---|
| IN + 既有 VIN 同 SUPPLY | 1 | 10/10 | 三组 | 空 / 空 | IN→VIN、OUT→VOUT、VIN one role, one node |
| OUT + 既有 VOUT 同 REG | 1 | 10/10 | 三组 | 空 / 空 | IN→VIN、OUT→VOUT、VOUT one role, one node |

全部 8 条 LDO 反例为 **8 passed in 20.28s**，`focused-d6d42ffcab`。直接邻域为 **163 passed / 2 skipped in 73.41s**，`focused-1b35063479`，L1 总计 74.12s。未跑全量。

## 变异复验

主代理执行 `evidence/715b_draw/mutate.py`，每项使用独立备份并在 finally 中恢复：

- 移除 IN→VIN：**5 failed / 3 passed**，包含两条新同网用例。
- 移除 OUT→VOUT：**5 failed / 3 passed**，同样包含两条新同网用例。
- 两次恢复后 SHA 均与实现前一致，复测 **8 passed in 20.36s**。

原始日志见 `mutation-remove-in.log`、`mutation-remove-out.log`、`mutation-restored.log`，结构化记录见 `mutations.json`。

## 文档与边界

已同步 roadmap、TASKMAP、SCHEDULE、handoff、draw-line、draw-agent-assets、docs/draw.md、任务书和 `tests/test_doc_claims.py`。文档原件在 `.tmp_715b_draw/docs-before/`。本批未做原生渲染、独立视觉、真机、全量、提交或发布。

声明钉首轮 **95 passed / 1 failed**。失败来自钉本身把 traceback 中重复的测试名计入次数，已改为只统计 `FAILED` 节点，`retry-failed-5623ab3196` 为 **1 passed in 0.75s**；没有把首轮失败改写成通过。

主代理约 18 个模型步骤，未新增子代理。探针曾先错误地把 OTHER 直接改名为已有网，触发重复 net id；改为合并成员后再测，未把该输入构造错误当成生产缺陷。一次日志目录创建顺序错误未执行测试，纠正后重跑。
