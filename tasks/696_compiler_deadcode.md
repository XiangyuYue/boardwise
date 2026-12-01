# 696-compiler / 零调用私有函数清理

> 状态：主代理验收通过，待提交。只删已双重证实零调用的私有定义，不碰 seat-first/test-only 合同。

来源 `evidence/compiler-audit-2026-12-01/COMPILER-HOLES.md` §1。当前树再次 grep 与 AST
可达性复核：`_arm_host_foot`、`_service_host_side`、`_band_text_reach`、
`_series_path_failure`、`_Context.module_local_net`、`_find_reference_path` 在 src/tests
均无调用。`build/lib` 是旧构建副本，不修改也不当作当前证据。

文件域：上述三个 src 文件与本文件。保留全部 seat-first 方法/函数和 test-only 入口；
不改行为、fixtures、build 产物；不真机、不 git（主代理提交）。

验收：AST 可解析、目标定义/调用为零、其余 dead/test-only 数量不变；相关 548D/548P、
页编译、validate_spec 聚焦测试通过；replay+620a/618 通过。纯删除无行为变异，验收用
独立可达性与测试，不制造凑数变异。
