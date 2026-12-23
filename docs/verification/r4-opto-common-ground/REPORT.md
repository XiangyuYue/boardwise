# R4① 光耦共地盲区修复与显式非隔离豁免 — 验证报告

任务：`r4-opto-common-ground-1223`；分支：`task/r4-opto-common-ground-1223`；基线：`774df9879b284ec9a98aeaaf2d5e97fe765c59b3`。

## 1. 结论与范围

在既有规则 `conn-optocoupler-shared-return`（`OptocouplerSharedReturn`）内修复了“阴极侧地网与发射极侧地网是**两个不同网名**、但由显式导电跨接件连成同一电气网络”的漏报盲区，并加入默认关闭、显式可审计的 `Boardwise.Isolation = "non-isolated"` 豁免。未新增规则、未改规则 id/顺序、未改 `paramspec.py`/`i18n.py`/任何 shared/parser/engine/CLI/contracts/fixtures。

本批**不涉及 L4 评测，也不声称 L4 或真机隔离合格**。

## 2. 根因与先红复现

基线 `src/boardwise/rules/connectivity.py` 的 `OptocouplerSharedReturn.check` 只用 `_connected_net(cathode)` 与 `_connected_net(emitter)` 比较**原始网名字符串**是否相等：

- 同一个非空网名（`GND` 或 `PGND`，无论名称是什么）直接 `cathode.net == emitter.net` → 已报 ERROR。基线旧测试 `tests/test_optocoupler_shared_return.py`：`29 passed in 0.25s`；新草稿中两条单网名用例在基线即为绿（15 passed 的一部分）。
- **真正可复现的盲区**：`PGND` 与 `GND` 是两个不同网名，但之间有 0 Ω 电阻（`0R`/`0Ω`/`0`/`0 ohm`/`0.0R`）或 Net-Tie/SolderJumper/JUMPER/Net-Tie-2P 等显式导电件（或两段 0 Ω 链 `PGND—MID—GND`）时，旧逻辑因 `cathode.net != emitter.net` 直接 `continue`，不报。

先红证据（修复前基线）：`run-tests --mode quick tests/test_r4_opto_common_ground.py` → `42 failed, 15 passed in 0.66s`。所有模型/规则均走生产入口：`enet_dict_to_model(..., product_only=True)`、`run_review`（`BUILTIN_RULES`）或 `OptocouplerSharedReturn.check`；CLI 用例走 `cli.main(["review", ...])` 落盘 `.enet` → `--json`。

## 3. 修法（仅改既有规则体）

- **识别复用既有函数**：`_roles`、`_family_matches`、`_connected_net` 原样复用；不硬编码位号、网名或特定板。
- **显式导电跨接件 `_explicit_tie`**：要求恰好两个已连接引脚、落在两个不同网；值为 0 Ω（复用 `parse_resistance_ohms`，并补 `0.0R` 这类零尾数写法 `_reads_zero_ohms`），或 value/MPN/`device_name`/`LCSC Part Name` 归一化后含 `NETTIE` / `SOLDERJUMPER` / `JUMPER`。非零电阻（`10k`/`1R`/`100`/`1M`/`0.1R`）不是跨接件。
- **确定性图搜索**：`_tie_adjacency` 按位号排序建无向图；`_tie_path` 用 BFS 找阴极网到发射极网的最短跨接链（多路径时按位号顺序确定）。证据保持器件自身引脚顺序；链 `PGND—MID—GND` 输出 `R90 (0R) pin1 @ PGND <-> pin2 @ MID ...`、`R91 (0R) pin1 @ GND <-> pin2 @ MID ...`。
- **默认安全侧**：`waiver` 仅当组件被识别为 4 脚光耦且 `Boardwise.Isolation` 是精确普通字符串 `"non-isolated"` 时成立。`check()` 无任何跨调用可变状态，排序与证据全部局部生成；`BUILTIN_RULES` 长度仍为 24、末位仍为该规则、`INTENT_RULES` 不变、`RULE_NAMES_ZH` 不变。
- 豁免记录已有的 finding 载体（INFO/WARN）披露，不新增 message/i18n 键；`rules/i18n.py` 与 `rules/paramspec.py` 未改。

## 4. 显式非隔离豁免合同

属性通道：组件实例属性 `Boardwise.Isolation`（读 `comp.props`）。这是 `Boardwise.*` 器件属性通道，不是 `paramspec.py` 的通用参数框架（该模块仍只有 `LdoFixedOutput`/`TvsStandoffRail`）。生产 `.enet` 模式 `enet_dict_to_model` 把 props 挂到 `Component.props`；`--review` 路径 `cli._load_model(..., product_only=True)`（`src/boardwise/cli.py:1510`），`.epro2/.eprj3` 路径仅在 `product_only=True` 时把 `Boardwise.*` 写入 `Component.props`（`src/boardwise/parsers/schematic.py` / `core/candidate.py:176-177`）。若某个非生产调用不传 `product_only=True`，声明不可见时按默认隔离安全侧报 ERROR（失败安全，不会静默豁免）。

| 输入（仅在已识别 4 脚光耦上） | 拓扑违规 | 拓扑干净 |
|---|---|---|
| 无属性 | 1 条 ERROR（旧行为/旧证据/旧 target） | 无 finding |
| `"isolated"`（精确普通字符串） | 1 条 ERROR | 无 finding |
| `"non-isolated"`（精确普通字符串） | 0 ERROR，1 条 INFO：`WAIVED`，证据含声明行 + 两脚网 + 跨接链，target 保留 `component_ref`/`pin_refs`/`net_refs` | 0 ERROR，1 条 INFO：声明 `recorded` 且 `nothing is waived`，可审计 |
| 其余任何已出现值（`""`、空白、大小写/空格/下划线变体、`True/False`、数字、`None`、list、dict） | 1 条 ERROR（证据多一行 `rejected invalid declaration`）+ 1 条 WARN（`invalid`/`rejected`/`NOT an exemption`，证据含 `repr(value)` 与类型名） | 1 条 WARN；绝不豁免 |
| 出现在非光耦/未识别 4 脚件上 | 该件不豁免；1 条 WARN `invalid target`/`not a recognised`，target 指向该件；光耦自身照常 ERROR | 仅 1 条 WARN `invalid target`，无 INFO |

其他 `Boardwise.*` 属性（如 `Boardwise.Source`/`Boardwise.Function`）不改变判定。

## 5. 正反例矩阵（全部在 `tests/test_r4_opto_common_ground.py`，57 条）

| 例 | 场景 | 断言/结果 |
|---|---|---|
| a | 两侧地并成同一 `GND` | 单条 ERROR，旧消息/证据/target；参数化 `GND`/`PGND` 均覆；CLI exit 1、summary ERROR=1 |
| b | 两侧地并成同一 `PGND` | 同上 |
| c | 既有跨地案例/旧全量 29 条 | `tests/test_optocoupler_shared_return.py` 29 passed；原有单网名/命名回退/多光耦/负控不回归 |
| d | 正常隔离 `PGND` vs `GND` 无跨接、未达发射极网的 0 Ω、非零电阻 | 不报（防过度报警）；`0R` 只连 `PGND—SEC_GND` 不报 |
| e | 普通 LED、1N4148 二极管、光电三极管；未知 XPC8170（数字脚名，隔离 family 匹配因果） | 不报；明确 4 角色引脚名（AN/CAT/EM/COL）仍按既有规则识别（既有 `test_unknown_mpn_with_four_named_roles_is_recognised` 不变） |
| f | 显式合法 `"non-isolated"` | 同网/跨接连 ERROR 消失，得 INFO `WAIVED`（证据与 target 完整）；干净拓扑得声明 INFO `nothing is waived`；CLI `review` exit 0、ERROR=0、INFO≥1 |
| g | 豁免值格式错误/空/bool/数字/None/容器 | 生成 ERROR（如有违规）+ WARN 披露，绝不静默通过；干净拓扑也 WARN；非光耦上合法 token 不产生 INFO |
| h | 不存在的位号/无效目标（U99 LDO、未识别 XPC8170） | `invalid target` WARN，target 指向该件，不豁免光耦；非光耦无 INFO |

草稿的最小调整（不削弱四组核心因果断言）：
1. `_from_enet` 改为 `enet_dict_to_model(..., product_only=True)`，对齐生产 `review/checkup` 加载参数。
2. 两条 XPC8170 lookalike 用例将引脚名改为数字 `("1","2","3","4")`：既有规则文档和旧测试 `test_unknown_mpn_with_four_named_roles_is_recognised` 明确“四角色引脚名”是独立识别路径；保留 AN/CAT/EM/COL 会使其被正确识别而非 lookalike。family/未识别目标的负控语义未被削弱。

## 6. 指纹与派生钉影响

`i18n.py`/`paramspec.py` 未改；仅 `rules/connectivity.py` 改动，因此 rulebody 指纹按配方独立推导。推导脚本（`E:\boardwise\.tmp_wt\r4-opto-common-ground-1223\.tmp_r4\derive_fingerprints.py`，单进程隔离运行）按 `review_eval.rulebody_fingerprint` 同一配方（36 个 `rules/**/*.py`，相对路径 + `\x00` + LF 折叠字节）及测试内 direct-only 老配方，分别用**备份的修改前 `connectivity.py` 字节**替换当前树中的该文件、其余 35 个文件保持当前字节计算：

| 量 | 修改前（推导/期望旧钉） | 修改后（推导/实测） |
|---|---|---|
| `connectivity.py` LF 折叠 SHA-256 | `6ffa5d400b6be482415f5db37975d03aa2b8842fb7a02f07e231640107bedfad` | `700847b63e5b4d9c317475daecd04d471ac5c81fd0822d74de8a7f741b4ce531` |
| direct 口径（`rules/*.py`） | `8999186d`（与旧钉一致） | `26f320e8`（与基线运行失败实际值一致） |
| recursive 口径（`rulebody_fingerprint`） | `e860054b`（与旧钉一致） | `b177dca4`（与库函数实测一致） |

原文件 SHA-256（raw）：修改前 `e65a9f8f96696ad91154e4ea7ca7b7eb860a9ebf707da81ed1d08702537284cb`，最终 `77d76446fb78561efb348e43eb512bbb6941914fd88eaf2737da7514afff4055`。旧/新推导与各自口径实测旧值/失败值完全对上，证明移动仅来自 `connectivity.py` 的预期内容变化，未改配方。已仅重钉允许域 `tests/test_126a_pcb_review_plumbing.py::test_the_rulebody_digest_covers_the_pcb_subpackage`：`assert old_digest == "26f320e8"`、`assert recursive == "b177dca4"`，并写注释。

邻域核对：`test_017_eval_metrics.py` 119 passed；`test_039c_review_flow.py` 33 passed；`test_018_cli_review.py` 32 passed；`test_064_paramspec.py` 未改仍绿。全仓源码/测试/contracts/docs/tools/tasks 扫描旧/新四个 digest 字面量，除 `test_126a`（本批改动）与另一批验证文档中的历史记录外，无其他跟踪文件钉住当前 rulebody。

**所有未改的越界指纹/合同测试红清单**：本轮无经证实的“由本批改动导致、落在 allowed 外”的红项。唯一未能执行的是 `tests/test_540c_differential.py`：`run-tests --mode focused tests/test_540c_differential.py` 在启动前被 `release_preflight` 拒绝，原因是工作树中 3 个既有 `tests/fixtures/drawapply/*.json` 为 CRLF 而 HEAD blob/manifest 为 LF：

- `tests/fixtures/drawapply/divider.circuit.json`：工作树 SHA-256 `b9c18edd…`（11 个 CRLF，541 B）vs HEAD/manifest `dd1cc2ef…`（530 B）
- `tests/fixtures/drawapply/divider.presentation.json`：工作树 `8e24caa1…`（10 CRLF，291 B）vs HEAD/manifest `39d0c390…`（281 B）
- `tests/fixtures/drawapply/library.json`：工作树 `3e71fe8d…`（76 CRLF，2405 B）vs HEAD/manifest `a4ec679d…`（2329 B）

这是基线 checkout 的 CRLF 环境问题，且夹具在禁触清单与 allowed 外，未修改。`contracts/differential/manifest.json` 的 `sources` 仅列夹具与 contracts 输入（不含 `src/boardwise/rules/**`），其冻结 producerVersions 仍为 `dcc659a6`；本批未改 contracts。建议 Integrator 在 LF 工作树复跑 `test_540c_differential.py`。

## 7. 变异验证（≥2；实际 3 组，均 cp 备份 + SHA 恢复）

固定备份：`.tmp_r4/mut/connectivity.fixed.py`，SHA-256 `77d76446fb78561efb348e43eb512bbb6941914fd88eaf2737da7514afff4055`。每组均跑 `run-tests --mode quick tests/test_r4_opto_common_ground.py`。

| 变异 | 语义破坏 | 先红读数 | 仍绿的断言解释 | 恢复 |
|---|---|---|---|---|
| M1 | `tie_path = self._tie_path(...)` → `tie_path = None`（禁用显式跨接分支，退回盲区） | `17 failed, 40 passed in 0.49s` | 直接同网名 ERROR、正常隔离、非零电阻、非光耦/普通二极管、未达发射极网跨接、同网纯负控仍绿——它们不依赖新增跨接分支；所有跨接正例/豁免/非法声明叠加跨接均红（含 `test_chain_of_two_zero_ohm_jumpers_pgnd_mid_gnd_is_error`、`test_valid_non_isolated_waives_explicit_tie_with_info_record`） | `Copy-Item` 还原，源/备份 SHA-256 均 `77d76446…`；复跑 `57 passed in 0.30s` |
| M2 | `waiver = False` → `waiver = True`（无声明也默认豁免） | `47 failed, 10 passed in 0.66s` | 仅显式合法 `non-isolated` 豁免及载体属性透传等 10 条仍绿；默认报出、isolated 仍 ERROR、全部非法声明/无效目标负控均红 | 同 SHA `77d76446…`；复跑 `57 passed in 0.30s` |
| M3 | 精确普通字符串校验 → `value is True or (isinstance(value,str) and value.strip().lower() == "non-isolated")` | `3 failed, 54 passed in 0.38s`（`[NON-ISOLATED]`、`[non-isolated ]`、`[True]` 三条负控红，合法豁免转 INFO/或 ERROR 消失） | 空串/空格/下划线/其他拼写/False/数字/容器仍被拒，说明其他负控不依赖被放宽维度、而 3 条严格钉抓住了类型冒充与宽松拼写 | 同 SHA `77d76446…`；复跑 `57 passed in 0.30s` |

三组恢复后均核对 `src/boardwise/rules/connectivity.py` 与 `.tmp_r4/mut/connectivity.fixed.py` 的 SHA-256 完全一致（`77d76446…`）。

## 8. 实测命令原始汇总

| 命令（均经 `swarm_task.py run-tests`，`--repo` 为本 worktree） | 原始汇总行 |
|---|---|
| 基线 `--mode quick tests/test_optocoupler_shared_return.py` | `29 passed in 0.25s` |
| 修复前基线 `--mode quick tests/test_r4_opto_common_ground.py` | `42 failed, 15 passed in 0.66s` |
| 修复后 `--mode quick tests/test_r4_opto_common_ground.py tests/test_optocoupler_shared_return.py` | `86 passed in 0.49s` |
| M1 `--mode quick tests/test_r4_opto_common_ground.py` | `17 failed, 40 passed in 0.49s`；恢复后 `57 passed in 0.30s` |
| M2 `--mode quick tests/test_r4_opto_common_ground.py` | `47 failed, 10 passed in 0.66s`；恢复后 `57 passed in 0.30s` |
| M3 `--mode quick tests/test_r4_opto_common_ground.py` | `3 failed, 54 passed in 0.38s`；恢复后 `57 passed in 0.30s` |
| `--mode focused tests/test_126a_pcb_review_plumbing.py tests/test_064_paramspec.py tests/test_011d_rules.py`（重钉前） | `1 failed, 135 passed in 24.09s`（仅 `test_the_rulebody_digest_covers_the_pcb_subpackage` 旧 direct 值） |
| 最终 `--mode focused tests/test_r4_opto_common_ground.py tests/test_optocoupler_shared_return.py tests/test_126a_pcb_review_plumbing.py tests/test_064_paramspec.py tests/test_011d_rules.py tests/test_owner_rules.py tests/test_agent_governance.py` | `261 passed in 66.31s (0:01:06)` |
| `--mode focused tests/test_017_eval_metrics.py` | `119 passed in 0.63s` |
| `--mode focused tests/test_039c_review_flow.py` | `33 passed in 482.23s (0:08:02)`（因前次命令被自动转入后台而重复一次，另一次同样 `33 passed in 480.33s`） |
| `--mode focused tests/test_018_cli_review.py` | `32 passed in 2.11s` |
| `--mode focused tests/test_540c_differential.py` | 未启动：预检 3 个 `tests/fixtures/drawapply/*.json` SHA-256 不符（见 §6） |

## 9. 残余风险与未覆盖

- 未做 `test_540c_differential.py`（环境 CRLF 预检阻塞）；未改 contracts/fixtures，交 Integrator 在 LF 树复跑。
- 规则是纯网表启发式：跨接只识别两脚已连接、值为 0 Ω（含 `0.0R`）或身份字样含 NETTIE/SOLDERJUMPER/JUMPER 的件；不解析任意连接器/多脚件内部的导电关系，也不把非零电阻/磁珠/焊盘网络当作显式跨接。
- 干净拓扑上合法 `non-isolated` 声明仍会每次产生 1 条 INFO 作为审计记录；消费者若只统计 ERROR/WARN 仍可见 summary INFO 计数。
- 未修改 `i18n.py`/`paramspec.py`，旧中文名与词条不变；豁免 INFO/WARN 复用原 rule id，不新增规则条数。
- 基线既有红 `tests/test_200a_report_integration.py::test_json_keeps_the_three_arrays_and_gains_no_part_list` 归 R1，未触、未重跑。
