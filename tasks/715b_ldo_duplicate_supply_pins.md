# 715B　LDO 别名与既有同名电源脚的同网边界

## ① 前因后果

715A 已在 LDO 局部归一化 IN/OUT，并验证异网冲突拒绝，但未单独固化“别名与既有 VIN/VOUT 同网即同节点”的回归。只读探针已证明当前生产对两种同网组合均为 1 候选、10/10 已接脚、hard/grammar 为空，并同时给出别名与 one role, one node 证据。本批只补覆盖，不预设生产改动。

## ② 当前树状态

HEAD `60e2276da096f942b0f9ff71919ce5f0c52eb73c`，混合未提交树。`ldo.py` 当前 SHA `1d65a5389dc2213c25dbe0bb53059160a88b17ede1f7bc16f987dbaa55267ae0`，与 715A 验收一致。测试原件备份在 `.tmp_715b_draw/before/`。

## ③ 文件域与禁触清单

只允许修改 `tests/test_715a_ldo_supply_aliases.py`，新建本任务书，写 `evidence/715b_draw/`、`.tmp_715b_draw/`。不改生产、公共角色表、既有其它测试或 fixtures；文档由主代理按实际结果同步。禁止全量、真机、git 写、删除、skip/xfail。

## ④ 交付物与验收

- IN 与既有 VIN 同 SUPPLY、OUT 与既有 VOUT 同 REG 各一条真实 compile。
- 每条均为 1 候选、10/10 已接脚、三组导体、hard/grammar 为空，且证据同时含 IN/OUT 别名和 one role, one node。
- 原异网冲突拒绝不得放宽。分别移除 IN、OUT 映射时，新断言必须参与变红，独立备份恢复并核 SHA。
- 重跑 715A/068N/053B/627A 邻域及文档声明钉。

## ⑤ 纪律与红线

不为凑绿改生产或删证据断言；不把同网重复脚当成两个独立节点，不把离线结果写成视觉或真机通过。单进程带超时，只跑 focused。

## ⑥ 预算与交卷格式

最多 20 步或 15 分钟。报告实际命令、汇总行、两项变异与恢复 SHA、未覆盖项。没有真实缺口时明确写生产未改。

## 交付结果（2026-12-16）

生产未改。`tests/test_715a_ldo_supply_aliases.py` 新增两条同网重复脚真实编译，各 1 候选、10/10 已接脚、三组导体、hard/grammar 为空，证据同时含 IN/OUT 别名和 one role, one node。

- 全部 8 条 LDO 反例 **8 passed in 20.28s**，入口 `focused-d6d42ffcab`。
- 直接邻域 **163 passed / 2 skipped in 73.41s**，入口 `focused-1b35063479`。
- 分别移除 IN、OUT 映射均 **5 failed / 3 passed**，两条新同网用例均参与变红；独立备份恢复后 8 passed，SHA `1d65a5389dc2213c25dbe0bb53059160a88b17ede1f7bc16f987dbaa55267ae0` 一致。
- 未做视觉、真机、全量、提交或发布。证据见 `evidence/715b_draw/REPORT.md`。
