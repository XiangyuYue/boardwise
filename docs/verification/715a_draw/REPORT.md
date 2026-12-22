# 715A — LDO 的 IN/OUT 电源脚角色归一化

## 结论与边界

本批只在 `grammar/ldo.py` 的局部 `SymbolProfile` 副本中归一化 `IN→VIN`、`OUT→VOUT`，不改公共角色表，不按型号或位号白名单放行。显式冲突 `electrical_role` 不覆盖；别名与既有 VIN/VOUT 分落不同网仍拒绝。068N 固定地证据与别名证据分别生成。

**离线指定范围通过，不代表任意 LDO、视觉、真机或发布通过。** 未做原生渲染、独立视觉、全量 pytest、提交或发布。

## 实现与反例

- `src/boardwise/engines/grammar/ldo.py` 新增 `_supply_role_profile`，只处理脚名精确为 IN/OUT 且角色为空或同为 IN/OUT 的脚。
- `tests/test_715a_ldo_supply_aliases.py` 共 6 条：IN/OUT 与原 VIN/VOUT 正例、IN 与既有 VIN 异网、OUT 与既有 VOUT 异网、缺 GND、显式冲突角色。
- 基线 `focused-9a90db257d` 为 **4 failed / 2 passed**。夹具最初把三脚 LDO 加三个两件误写为 10 脚，实际为 9 脚；已改为从符号表计算并钉住 9，未放宽任何逐脚连接断言。
- 实现后 `focused-9cae47148e` 为 **6 passed in 11.13s**。

## 真实 LDO3 前后对照

真实样本来自 `<local>/dsh\easyedatool-re-bundle\evidence\models\demo01_P1.esch2`，脚为 1=GND、2=OUT、3=IN。解析器原始 `symbol_ref` 为 `b1a0ad60c8f1bde3`，不是标题 `LDO3`；复验保留原始 UUID 作为 profile 键，避免键合同混淆。

| 输入与源码 | 结果 |
|---|---|
| UUID 修正 + 基线 ldo.py | 0 候选，no part maps VIN/VOUT/GND onto three different connected nets |
| UUID 修正 + 本批 ldo.py | 1 候选，9/9 已接脚，三组导体，hard/grammar 均为空 |

旧代码回退复验 `REAL BEFORE returncode=1`，恢复后 SHA 为 `1d65a5389dc2213c25dbe0bb53059160a88b17ede1f7bc16f987dbaa55267ae0`。真实证据见 `real-before.json`、`real-after.json`、`real-after.layout.json` 及对应 log。角色证据明确含 `LDO supply alias IN→VIN on pin 3` 与 `OUT→VOUT on pin 2`。

## 独立变异与聚焦回归

主代理独立执行 `evidence/715a_draw/mutate.py`，每项使用独立备份并核 SHA：

| 变异 | 失败读数 | 恢复 |
|---|---|---|
| 移除 IN→VIN | **3 failed / 3 passed**，退出 1 | SHA 与实现后相同 |
| 移除 OUT→VOUT | **3 failed / 3 passed**，退出 1 | SHA 与实现后相同 |
| 两项恢复后复测 | **6 passed in 10.37s**，退出 0 | `1d65a5389dc2213c25dbe0bb53059160a88b17ede1f7bc16f987dbaa55267ae0` |

直接邻域命令：

```powershell
& .venv/Scripts/python.exe -B -X utf8 tools/release_check.py focused tests/test_715a_ldo_supply_aliases.py tests/test_068n_fixed_ldo.py tests/test_053b_grammar.py tests/test_053b_drawcompiler.py tests/test_627a_grammar_gates.py
```

实测 **161 passed / 2 skipped in 71.85s**，`focused-b4256bacf8`，L1 总计 72.73s。基线同域为 155 passed / 2 skipped，本批新增 6 条，无新增红项。跳过项未改写为通过，未跑全量。

## 执行记录

主代理约 50 个模型步骤，负责最小实现、反例、真实复验、两项变异和文档同步。共派出 3 个实现/测试代理：`ldo-alias` 因上下文重置未实施，`ldo-alias-impl` 持续无产出后停止，`ldo-alias-tests` 因服务端 HTTP 550 失败；均未留下实现 diff。随后由主代理完成这个单文件缺口，没有重复继续派单。未使用 workflow，未跑真机或 daemon。

文档已同步 `docs/roadmap.md`、`tasks/TASKMAP.md`、`tasks/SCHEDULE.md`、`docs/handoff.md`、`docs/draw-agent-assets.md`、`tasks/draw-line.md`、`docs/draw.md`、本任务书及 `tests/test_doc_claims.py`。文档原件与 SHA 清单在 `.tmp_715a_draw/docs-before/` 和 `docs-before.sha256`。文档声明钉 `focused-e5b260f97b` 为 **95 passed in 5.03s**。

仅覆盖一个真实 LDO3 与本批合成边界；别名与既有同名脚的更多同网组合、其它 LDO 型号和原生视觉留待后续批次。
