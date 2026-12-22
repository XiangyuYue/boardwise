# 715A　LDO 的 IN/OUT 电源脚角色归一化

## ① 前因后果

参考 demo01 的真实 LDO3 使用 1=GND、2=OUT、3=IN，几何为左两脚、右一脚。现有 LDO grammar 只绑定 VIN/VOUT/GND，公共角色表把 IN/OUT 保留为普通方向角色，不能用全局改名解决。先验证真实样本拒因，再只在 LDO 内归一化无冲突的 IN→VIN、OUT→VOUT。

## ② 当前树状态

HEAD `60e2276da096f942b0f9ff71919ce5f0c52eb73c`，混合未提交树。drawcompiler SHA `ba50795340b8edeb61dfc66b8b60c34d3ee57e433b5ae961f64f61f6e26dd0a3`。ldo.py 含有 068N 的既有修正，必须逐 hunk 保留并先备份。

## ③ 文件域与禁触清单

实现阶段只允许修改 `src/boardwise/engines/grammar/ldo.py`，新建 `tests/test_715a_ldo_supply_aliases.py`，写 `evidence/715a_draw/` 和 `.tmp_715a_draw/`。禁止改公共角色表、drawcompiler、其它 grammar、fixtures、真实输入、竞品包、真机和 git。禁止按型号/位号白名单放行。

## ④ 交付物与验收

- 从 `demo01_P1.esch2` 经 `collect_symbol_details/from_parsed_symbol` 读取真实 LDO3，记录生产前拒因。
- IN/OUT/GND 应绑定为输入、输出、地，compile 后逐脚分组、hard/grammar 通过；原 VIN/VOUT 路径保持。
- IN 与既有 VIN 或 OUT 与既有 VOUT 若指向不同网，必须拒绝，不能合并猜测。缺 GND 仍拒绝。
- 分别移除 IN、OUT 归一化的两项生产变异先红，cp+SHA 恢复后绿。
- 聚焦新测试、068N、053 grammar/drawcompiler、627A 等直接影响面。真实样本只作证据，不变成仓库外依赖。

## ⑤ 纪律与红线

实现前备份 ldo.py，禁止 git restore。单进程带超时，只跑 release_check focused，不扩页框/预算/门槛，不 skip/xfail。没有证据不得改公共角色表或生产其它文件。

## ⑥ 预算与交卷格式

最多 40 步或 30 分钟。报告真实拒因、diff、命令汇总、两项变异和恢复 SHA、未覆盖项。主代理独立复核，不把离线通过写成视觉或真机通过。

## 交付结果（2026-12-16）

已修改 `src/boardwise/engines/grammar/ldo.py`，新增局部 `_supply_role_profile`；公共角色表未改，068N 固定地证据与别名证据分开。新增 `tests/test_715a_ldo_supply_aliases.py` 六条用例。

- 新测试基线 4 failed / 2 passed，其中 IN/OUT 正例与两项异网冲突失败；修正夹具总脚数为 9 后，实现后 6 passed。
- 真实 LDO3 使用解析器原始 UUID 键，修正键映射后旧代码仍 0 候选，新代码 1 候选；9/9 已接脚、三组导体、hard/grammar 为空。
- 直接邻域 **161 passed / 2 skipped in 71.85s**，入口 `focused-b4256bacf8`。
- 分别移除 IN、OUT 映射均 **3 failed / 3 passed**；每次以独立备份恢复，SHA `1d65a5389dc2213c25dbe0bb53059160a88b17ede1f7bc16f987dbaa55267ae0` 一致，恢复后 6 passed。
- 未做视觉、真机、全量、提交或发布。完整报告与原始日志见 `evidence/715a_draw/REPORT.md`。
