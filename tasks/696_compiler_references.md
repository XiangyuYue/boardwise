# 696-compiler / 页级悬空引用

> 状态：主代理验收通过，待提交。页级与单模块对四类引用给出同一 fail-closed 判决。

来源 `evidence/compiler-audit-2026-12-01/COMPILER-HOLES.md` §2.1：`mainPaths`、
`portRoles`、`directWiringObligations`、module `userLocks` 在 `_module_view` 过滤前未核对，
页级 0 失败而单模块 4 失败。

文件域：两个编译器的引用检查、新 `test_696_page_references.py`。抽共享helper，不复制
第三套规则；page lock 仍由原检查独占，不重复。不过滤器、布局、fixtures；不真机、不 git。

验收：旧代码 4:0；新代码四类各一、合法引用零新增、page lock 不重复；两项变异先红；
相关引用/页锁/页编译回归与 replay 通过。
