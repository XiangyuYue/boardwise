# 光耦两侧共地审查规则修复批验证报告（opto-iso-rule-1223）

> 性质：审查线规则缺口修复批（岳 2026-12-23 早「都批准」授权）。前序查因报告见 [../optocoupler-review-gap-1222/REPORT.md](../optocoupler-review-gap-1222/REPORT.md)。
> 边界声明：本报告与规则代码由 Integrator 以本地 merge commit 合入 `main`（合入 SHA 以 `git log` 为准）。**已发布到 GitHub 的预发布版 `v0.6.9-rc.1`（tag 指向 `9f2c3ca`）不包含本规则**；本批合入后的本地 `main` 新提交**未推送远端**（push 与新版本发布须岳另行逐次批准）。全程未跑 L3 `full`、未碰 `tests/fixtures/`、未跑真机 bridge（规则为纯离线网表拓扑判定，`allow_bridge=false`）。

## 1. 交付了什么

新增内置原理图规则 **`conn-optocoupler-shared-return`**（中文名「光耦隔离两侧共地」），类 `OptocouplerSharedReturn`（继承纯拓扑 `Rule` 基类，**不是** `FactsRule`/`OutcomeRule`）：

- **位置**：实现于 `src/boardwise/rules/connectivity.py`（owner `review`），注册于 `src/boardwise/engines/review.py` 的 `BUILTIN_RULES` 末尾（**不进** `INTENT_RULES`），中文名登记于 `src/boardwise/rules/i18n.py`，包导出同步于 `src/boardwise/rules/__init__.py`。
- **为什么天然不被「缺货架手册」或 `accept-unknown` 绕过**：规则直接读取同一器件 `Pin.number` / `Pin.name` / `Pin.net` 做拓扑判定，**不读 `blocklib/parts.json`、不调用货架加载函数**（有 monkeypatch 测试专门在货架读取函数抛 `AssertionError` 时验证照常报 `ERROR`）。`accept-unknown` 只处理未审手册项，不会清除已产出的 `Finding`。

### 识别与判据

1. **光耦识别（二选一，均不依赖货架 facts）**：
   - (A) 器件身份字符串（`mpn`、`value`、`props['device_name']`、`props['LCSC Part Name']`）命中显式白名单的 4 脚晶体管输出光耦族：`PC817`、`LTV817`/`LTV-817`、`EL817`、`TLP181`、`TLP291`、`PS2501`、`CNY17`、`4N25`/`4N26`/`4N28`/`4N35`/`4N37`（左边界排除字母数字前缀、右侧拒绝紧跟更多数字，`PC817X2NIP0F` 字母后缀正常识别）；
   - (B) 即使型号不在白名单（如厂内自定义料号），引脚名无歧义凑齐 `AN`/`CAT`/`EM`/`COL` 四类角色且落在 4 个不同脚号上。
2. **阴极/发射极角色解析**：先按规范化脚名（`CAT`/`CATHODE`/`K` 为阴极，`EM`/`EMITTER`/`E` 为发射极）无歧义解析；按名不唯一时仅在型号族命中且脚名不矛盾的前提下回退 pin `2`=阴极、pin `3`=发射极（pin2 名叫阳极/发射极/集电极、或 pin3 名叫阴极/阳极/集电极均拒判跳过）。解析不出可靠角色就不猜。
3. **违规条件与 `Finding` 形状**：阴极脚与发射极脚是不同引脚、二者 `net` 均为非空且非 `NC`/`N/C`、且 **`cathode.net == emitter.net`**（不限网名是否叫 `GND`，叫 `RET_X` 也构成跨隔离直流导体桥）→ 每颗器件产 1 条 **`severity="ERROR"`**、`level="L1-connectivity"` 的 `Finding`，`target` 带 `component_ref`、`pin_refs=[cathode, emitter]`、`net_refs=[共享网]`；`expected_before`/`suggested_after` 留空（把哪一侧改接到哪个新地网是设计决定，规则不猜修复方向）。

### 覆盖边界（如实披露）

- 覆盖 4 脚晶体管输出光耦及脚名四角色自证的光耦；**不覆盖** 6 脚逻辑输出光耦、可控硅输出光耦、光 MOS 继电器（引脚与隔离参考语义不同，刻意不混判）。
- 判的是**直接同网导体桥**（两脚在同一网名上）；不追踪经 0Ω 电阻/磁珠/铜皮间接相连的两张地网，也不测安规爬电距离。
- 只要违规，普通 `review` 因 `ERROR > 0` 返回 exit 1，`draw apply` 的新增 `Finding` 闸自动拦截（`ERROR` 连 `--force` 也不豁免），`checkup` 的 findings/报告/`ERROR` 计数均包含该违规。

## 2. 派生钉同步（只改正当对应项，未放宽语义）

| 文件 | 改动 | 因果说明 |
| --- | --- | --- |
| `README.md` | `23 design rules`→`24`、`23 条设计规则`→`24` | `test_doc_claims.py::test_readme_rule_count_matches_builtin_rules` 要求 README 规则数等于 `len(BUILTIN_RULES)` |
| `tests/test_011d_rules.py` | `len(ids) == 23`→`24` + 注释 | 注册表计数钉 |
| `tests/test_064_paramspec.py` | `len(ids) == 23`→`24`；函数名 `_23_`→`_24_` | 注册表计数钉；改名前已 `git grep` 确认无外部引用 |
| `tests/test_126a_pcb_review_plumbing.py` | 第 205 行 `len(BUILTIN_RULES)` 23→24；`test_the_rulebody_digest_covers_the_pcb_subpackage` 的 `old_digest` `3606eb5f`→`13b01bc6`、`recursive` `c27abdad`→`719795a3` + 因果注释 | 新类写在 `rules/connectivity.py`（`rules/` 直接文件），按原配方重算两摘要必同步移动；配方未改、`rules/pcb/` 未动、`contracts/differential` 冻结 golden 未重生成。Integrator 在最终字节上独立复算两值与断言完全一致 |
| `tests/test_optocoupler_shared_return.py` | 新建，最终 **29 条**用例（初版 28 条 + 收尾新增 1 个含双断言的反向测试函数） | 纯内存合成模型 + `tmp_path` 临时 `.enet`，零 `.epro2`/fixture 入库 |

Worker 分支内提交（`base_sha = 9f2c3ca5df6e89c7ea9c76674784176e4592758d`）：

- `7195b6b746fa605bcd781094d0b6c0ddffae1f47`（`Add optocoupler shared-return rule (conn-optocoupler-shared-return)`）
- `cd101aede1b51b8a7bbfb0bd6869b47fd39b731c`（`Tighten optocoupler fallback guards and update rulebody pins`）

## 3. 变异验证（Worker 2 项 + Integrator 独立 1 项，全部先红后还原复绿）

所有变异均先 `cp`/写字节备份并记 SHA-256，还原用备份字节覆盖（禁 `git checkout --`），核对 `sha256_before == sha256_after` 后复跑确认绿。

| 变异 | 操作 | 先红实测 | 还原 SHA 核对与复绿 |
| --- | --- | --- | --- |
| Worker ① 谓词 | 把共享网判定 `cathode.net != emitter.net` 分支改成恒进入（`if True`） | `21 failed, 7 passed`（含 PC817 真实形状、数字回退、非地网 `RET_X`、四角色识别等 21 条） | `sha256_before == sha256_after: True`；复绿 `28 passed` |
| Worker ② 注册 | 从 `BUILTIN_RULES` 移除 `OptocouplerSharedReturn(),` | `2 failed`（本规则注册集成测试 + `test_018_cli_review.py::test_every_rule_id_in_this_build_has_a_chinese_name`） | `sha256_before == sha256_after: True`；复绿 `2 passed` |
| **Integrator 独立** 严重度 | 仅把 `OptocouplerSharedReturn` 的 `severity="ERROR"` 改为 `"WARN"` | **`20 failed, 9 passed`**，明确含 `test_cli_review_exit_code_and_json_follow_the_rule`——证明 CLI exit 1 确由本规则的 `ERROR` 驱动而非别的测试巧合 | `sha256_before == sha256_after: True`（`31aa6d19…`）；复跑 **`29 passed`**（即该文件全部 29 条用例复绿） |

## 4. 真实历史归档只读端到端对照

输入：本地未跟踪归档 `E:\boardwise\.tmp_pwrcal_1222\live_aa_export.epro2`（只读，未复制进 git）。基线为改动前实测（查因报告 §2.1/§2.2），改动后为 Worker 在任务 worktree 用同一 CLI 实测。

| 项目 | 改动前（`9f2c3ca` 基线） | 改动后（`cd101ae`） |
| --- | --- | --- |
| 普通 `review` 退出码 | **0**（漏报放行） | **1**（正确拦截） |
| 普通 `review` 计数 | `0 ERROR, 2 WARN, 7 INFO` | **`2 ERROR, 2 WARN, 7 INFO`** |
| `U16`/`U18` 命中情况 | 0 条 | 板 `bw_ldo_vcc` 的 `U16` 与 `U18` 各 1 条 `conn-optocoupler-shared-return`（`ERROR`），`pin_refs=['2','3']`、`net_refs=['GND']` |
| `checkup` findings 中的本规则条数 | 0 | **2 条**（`U16`、`U18` 各 1 条 `ERROR`） |
| `checkup` `ERROR` 总数与 `verdictWhy` 首条 | `112` 项 ERROR（`112 项 ERROR`） | **`114` 项 ERROR**（`114 项 ERROR`） |
| `checkup` `completion.verdict` | `incomplete`（exit 1） | 仍 `incomplete`（exit 1）——因为该历史归档本来就有 23 颗缺手册未审、空板覆盖、解析丢弃、PCB DRC 未运行等既有覆盖缺口；本批未改动这些非光耦覆盖口径，也没有把既有缺口涂成通过 |

其余 `verdictWhy` 条款保持基线原样（23 颗器件缺手册未审、2 条 warning 待分诊、2 块板读出 0 器件 `Board1`/`Board3`、解析丢弃 1 项、PCB DRC 未运行）。

## 5. 官方测试读数（Worker L1 聚焦 + Integrator L2 `release`）

### Worker L1 聚焦（均经 `swarm_task.py run-tests` 串行）

- 批次 1（初轮）：`1 failed, 195 passed in 22.06s` —— 唯一失败为尚未授权重钉的 `test_126a` 摘要钉（本报告 §2 已正当重钉，收尾轮已绿）；其余全过。
- 批次 2：`237 passed, 2 skipped in 51.77s`（exit 0，`test_doc_claims`/`test_doc_wave1_parts_cleanup`/`test_layer_rules`/`test_owner_rules`/`test_540_cli_review`/`test_072_coverage_gate`）。
- 批次 3：`302 passed in 142.04s`（exit 0，`test_checkup_cli`/`test_091`/`test_092`/`test_093`/`test_191b`/`test_017`）。
- 批次 4：`96 passed in 442.62s`（exit 0，`test_039c`/`test_review_eval`/`test_176`/`test_107`）。
- 收尾后指定 5 文件复跑：`197 passed in 21.38s`（exit 0，`test_optocoupler_shared_return`/`test_126a`/`test_064`/`test_011d`/`test_018`）。
- 每次 `swarm_task.py closeout` 收尾与重收尾均 `"ok": true`、`"violations": []`、`dirty_tracked=[]`、`untracked=[]`。

### Integrator 官方 L2 `release`（在 worktree 最终字节上执行，未跑 L3）

运行方式：Integrator 在 `E:\boardwise\.tmp_wt\opto-iso-rule-1223` 上调用 `python tools/release_check.py release <显式测试文件列表>`（自动追加 `tests/test_repo_hygiene.py`，`-n 0`、独立 basetemp，子进程 `PYTHONPATH=<worktree>\src`、`TEMP/TMP=<worktree>\.tmp_swarm_tmp`、共享 `BOARDWISE_TEST_SLOT_DIR`）。两轮目标不重叠，合计覆盖**全部 24 个引用 `BUILTIN_RULES`/`RULE_NAMES_ZH`/`rulebody_fingerprint` 的测试文件**以及 owner/layer/governance/differential/CLI 邻域，避免单轮 pytest 超过 L2 单步 1200 s 上限。未跑 L3 `full`、未传 `--approve-repeat`、未携带未改动的二进制 `--asset`（本次为源码规则补丁，不发布新二进制附件）。

#### 第 1 轮（新规则 + 计数钉 + i18n + 重型规则评估/夹具回归文件）

- 命令：`python tools/release_check.py release tests/test_optocoupler_shared_return.py tests/test_011d_rules.py tests/test_064_paramspec.py tests/test_126a_pcb_review_plumbing.py tests/test_018_cli_review.py tests/test_039c_review_flow.py tests/test_review_eval.py tests/test_176_sampling_bias.py tests/test_107_dup_net_unproven.py`（入口自动追加 `tests/test_repo_hygiene.py`，共 10 个文件）
- 轮次目录：`release-c5f502f912`（位于 worktree 本地 `.tmp_release_checks/v0.6.9-rc.1/`，`result.json` 已备份至主仓本地 `.tmp_pwrcal_1222/l2_opto_rule_results/`，不入库）
- 实测退出码：`0`；`status="passed"`，`seconds=468.75`，`pending=[]`；pytest 汇总行原文：**`297 passed in 468.14s (0:07:48)`**（`failed=[]`、`skipped=0`、`unverified=[]`）。
- 包含 `tests/test_126a_pcb_review_plumbing.py` 的 `test_the_rulebody_digest_covers_the_pcb_subpackage`（摘要钉 `13b01bc6` / `719795a3` 通过）。

#### 第 2 轮（owner/layer/governance/doc/覆盖闸/CLI 报告/eval 差分及剩余全部引用注册表文件）

- 命令目标（26 个点名文件，入口自动追加 `tests/test_repo_hygiene.py`，共 27 个文件）：`test_doc_claims.py`、`test_doc_wave1_parts_cleanup.py`、`test_layer_rules.py`、`test_owner_rules.py`、`test_540_cli_review.py`、`test_540_shared_naming.py`、`test_072_coverage_gate.py`、`test_checkup_cli.py`、`test_091_intent_direction.py`、`test_092_rail_ratings.py`、`test_093_arch_closure.py`、`test_094_sense_bias.py`、`test_191b_shelf_merge.py`、`test_017_eval_metrics.py`、`test_035_patchpin.py`、`test_068q3_eval.py`、`test_190_part_kind.py`、`test_611_patchpin_wire_contract.py`、`test_epro2_model.py`、`test_injected_variants.py`、`test_review_quality_068.py`、`test_038m_device_differential.py`、`test_038n_footprint_differential.py`、`test_038t_footprint_declared.py`、`test_agent_governance.py`、`test_dsh_plugin_sync.py`（均带 `tests/` 前缀传给 `release_check.py release`）
- 轮次目录：`release-f0ce5f3a4c`（`result.json` 同样已备份）
- 实测退出码：`0`；`status="passed"`，`seconds=244.08`，`pending=[]`；pytest 汇总行原文：**`895 passed, 3 skipped in 243.33s (0:04:03)`**（`failed=0`、`unverified=0`）。

#### 汇总

- 两轮均为正式 **L2 `release`** 结果，`L2 release passed` 各出现一次；合计执行 **`1192 passed`、0 失败、3 跳过**（3 个跳过为既有条件跳过项；`tests/test_repo_hygiene.py` 由入口在两轮各自自动附带各跑 1 次，其余 35 个点名测试文件互不重叠，两轮合计恰好无遗漏覆盖 §5 列出的全部影响面文件）。
- L2 执行前后 worktree `git status --porcelain --untracked-files=all` 均为空，HEAD 保持 `cd101aede1b51b8a7bbfb0bd6869b47fd39b731c` 未动。
- **未运行 L3 全仓测试**（本次未获 L3 授权，亦不需要 `--approve-repeat`）。以下验证报告与上述 2 笔任务提交由 Integrator 在同一笔 merge commit 合入本地 `main`。

## 6. 合并后仍需岳决定的事项

1. 本批合入本地 `main` 后的提交**尚未 push**（岳此前批准的 push 范围是 `0.6.9-rc.1` 的 24 笔 `9f2c3ca`；按红线后续 push 仍需逐次点头）。
2. 若要让用户拿到带光耦隔离审查规则的安装包，需要另起一个候选版本（例如 `0.6.9-rc.2`）走版本钉、构建、L2（含附件哈希）与发布说明流程；`v0.6.9-rc.1` 发布说明里已如实写明它不含光耦共地规则，**不建议**覆盖改写已发布的 `v0.6.9-rc.1` 附件。
3. 若未来发现其它 4 脚光耦料号未进白名单（例如 `LTV-357`、`EL357` 等 SOP-4 小体积料），可按本规则的家族正则模式增补并配正负测试；本批未做未经验证的型号穷举。
