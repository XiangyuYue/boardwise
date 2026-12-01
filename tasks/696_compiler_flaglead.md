# 696-compiler / 单模块 flagLeadLimit

> 状态：主代理验收通过，待提交。只补 standalone compile 的第三个文档预算键。

来源 `evidence/compiler-audit-2026-12-01/COMPILER-HOLES.md` §2.2：页级入口会消费
`flagLeadLimit`，单模块只灌 rail/gnd，文档 30/120 都按默认 60。

文件域：`drawcompiler.compile` 入口与新 `test_696_compiler_budget.py`。不改页级入口、
旗标搜索、阈值、fixtures；不真机、不 git（主代理提交）。

验收：文档 30/120 在默认预算下被消费；显式非默认 90 不被覆盖；未声明零变化；两项变异
先红后恢复；相关 053f/543/548 聚焦与 replay 通过。
