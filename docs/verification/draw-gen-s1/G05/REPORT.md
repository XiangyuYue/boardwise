# G05 交卷报告 — 独立双绘评测合同、防污染台账与可执行指标校验器

- 任务 ID：`draw-gen-s1-g05`；分支：`task/draw-gen-s1-g05`；owner：`draw-gen-s1-g05`
- 任务 worktree：`E:/boardwise/.tmp_wt/draw-gen-s1-g05`
- 基线 `base_sha`：`cfd112e920d2ba9ddf78058951fe9c57463c98ac`
- 机器白名单（`.boardwise-task.json`）：`docs/verification/draw-gen-s1/G05`
- 上游只读参考（未改任何上游文件）：GOV1 总纲 `E:/boardwise/.tmp_wt/draw-gen-s1-gov1/docs/draw-development-process.md`（§2.1、§3.4–3.6、§4.4，行号依据见 `PROTOCOL.md` §0）；G03 `E:/boardwise/.tmp_wt/draw-gen-s1-g03/docs/verification/draw-gen-s1/G03/`（`STAGE2_PLAN.md` §4 字段建议与七桶归因）。
- 边界执行声明：全程零 `src/`/`tools/`/`tests/` 改动、零编译器/布局器/布线器扩充、零真机/bridge/GUI 操作、零联网、零第三方包、未 push、未 merge 到 main、未派生子代理、未执行任何文件直删。

## 1. 交付文件清单（均在 `docs/verification/draw-gen-s1/G05/` 内）

| 文件 | 内容 |
| --- | --- |
| `PROTOCOL.md` | 面向主代理与评测执行者的双绘评测协议：题面/源根标识与防同源拆模块跨集、岳原件与题面交接、`problem_id`/`source_project_id`/`derived_from_source_id` 规则、A/B 目录与网络隔离、首稿 `Copy-Item` 复制快照+SHA-256 清单封存步骤（严禁移动后删原件）、03/C/D 输入最小化清单（不给实现者推理说明）、责任子代理与审查者 ID 记录、失败/拒答/超时/干预/工具改动/七桶归因记账、指标公式与硬拒/警告分界、CLI 与正式报告必须引用原始 manifest JSON 路径+SHA-256 |
| `schemas/manifest.schema.json` | JSON Schema draft 2020-12 单题结构镜像；`required` 与脚本 `REQUIRED_MANIFEST_KEYS` 在自测中断言一致 |
| `schemas/batch.schema.json` | JSON Schema 批次结构镜像（`oneOf` 支持非空数组或含 `items` 非空数组对象） |
| `templates/manifest.template.json` | 合法示例 manifest（含首稿/终稿、C 四桶与 Protel2 逐脚示例），实测 `validate` 退出 0 |
| `templates/batch.template.json` | 合法示例批次 `{batch_id, items:[...]}`（题 1 完整已审，题 2 A 侧超时未审且已封存、B 侧完整，展示 `not_reviewed_count` 与分母恒为 2），实测 `validate-batch` 退出 0 |
| `scripts/dual_draw_ledger.py` | 纯标准库单文件脚本：纯函数 API `validate_manifest` / `validate_batch` / `compute_metrics`，CLI `--self-test` / `validate` / `validate-batch` / `report --out [--force]`，42 个自测用例 + 4 项纯内存变异自证 |
| `REPORT.md` | 本报告（实测原样输出、变异自证说明、防住的典型造假手段、commit 与 closeout 证据） |

## 2. 脚本关键设计口径（与任务书 §④ 一一对应）

1. **一图一子代理与审查独立**：`owner_drawing_subagent_id` 必须是单个非空字符串，拒绝数组/字典与含空白或 `, ; 、 |` 拼接的多人串；A、B owner 必须不同，A、B `owner_worktree`（或 `owner_dir`）非空且不得相同；`reviewers` 四个 ID 均非空且均不等于 A/B owner；除 C/D 允许兼任（自动写 `warnings` 与 `reviewer_overlap_notes`，报告也带出声明）外其余审查角色两两相同即硬拒。
2. **双绘独立标志严格报错**：A `used_easyedatool`/`saw_b_artifacts`、B `used_boardwise_drawing_for_B`/`saw_a_artifacts` 必须显式为布尔 `false`；`true`、缺失或非布尔一律硬报错（严格报错策略），`compute_metrics` 与 `report` 对污染批次直接拒绝计算/写出。
3. **题面一致与附源披露**：`prompt_sha256`/`a_prompt_sha256`/`b_prompt_sha256` 必须均为 64 hex 且三者完全一致；`open_nl` 带 `hidden_source_netlist_given_to_both=true` 硬拒（有附源须 `problem_kind="schematic_repro"`）。`model_config` 含非空 `provider/model/reasoning_effort` 与可选 `difference_note`，`budget_limits` 的 `max_steps/max_minutes` 须 `>0`。
4. **首稿纯洁性 vs 语法通过的分界（严格按任务书）**：`first_pass` 中 `sealed_before_review_bool=false`、`tool_code_changed_during_run_bool=true`、`manual_design_or_drawing_interventions_int>0`，或缺 `sealed_at_utc`、SHA 清单为空时，`validate` 仍返回 `ok=True` 并给中文 `warnings`；但首次独立完整成图与首稿三关率分子一律判 false（且 `pending`/`unverified` 恒不计完成分子）。`final` 独立计终稿（人工干预/改工具不抹掉终稿，另由干预均值与 `tool_change_dependency_count` 体现）；`final` 缺省不拿 `first_pass` 顶替。
5. **批次防污染**：血缘标识（`source_project_id` 与 `derived_from_source_id` 根标识）跨 `dev`/`regression`/`blind` 任意两集硬拒；`split="blind"` 且 `ever_used_for_tuning=true` 单题与批次双拒；同批混入 `e2e_prompt` 与 `same_netlist_replay` 硬拒（同网表复测单独编号/预算/分母另跑纯批次）；重复 `problem_id` 硬拒；空批次零分母硬拒。
6. **指标与反虚报**：四个比率均输出 `{numerator, denominator, fraction, percent}`（分母恒 `assigned_count`，`fraction` 精确不四舍五入，另给 `percent`）；`status_counts` 覆盖全部允许状态并用显式 `if sum != assigned: raise AssertionError` 内部断言；`requirement_coverage` 与 `pin_match` 只汇总已提供 `c_review`（四桶非负整数且和>0，防全 0 假审）与真实 `pin_match` 的题，完全未审时输出 JSON `null` 并给 `not_reviewed_count`；`avg_intervention_count` 与 `avg_wall_minutes` 均附 reported/missing 计数；`comparison` 逐项并列 A/B 不合成单一总分。
7. **衔接 G03 与总纲附加闸**：`three_gates_passed_bool=true` 若附 `three_gates_detail` 且 `expectedNetlistChecked=false` / `skipped` 非空 / `negative_control_all_failed=false` 硬拒（防恒绿对拍与 lint 跳过冒充三关）；`attribution` 支持七桶（含 G03 的 `primaryBucket` 无圈号/带圈号写法），判⑥/⑦工具桶必须附非空 `excluded_agent_buckets`、`minimal_repro_command`、`receipt_path`。

## 3. 实测命令与原样输出

### ① `--self-test`（纯内存 + 只读打开模板/schema + 4 项内存变异自证）

命令：

```text
E:\boardwise\.venv\Scripts\python.exe E:\boardwise\.tmp_wt\draw-gen-s1-g05\docs\verification\draw-gen-s1\G05\scripts\dual_draw_ledger.py --self-test
```

真实退出码：`0`；stdout 原样全文：

```text
  [PASS] 01_合法开放自然语言双绘
  [PASS] 02_合法原理图复现盲测双绘且附源已披露
  [PASS] 03_C与D兼任允许但自动在报告声明
  [PASS] 04_模板manifest文件只读json_load且validate通过
  [PASS] 05_模板batch文件只读json_load且validate-batch通过
  [PASS] 06_JSON_Schema文件合法且required与脚本常量一致
  [PASS] 07_batch支持顶层数组与items对象两种形态
  [PASS] 08_两人共画一张_数组owner报错
  [PASS] 09_两人共画一张_逗号拼接多人串报错
  [PASS] 10_A与B责任子代理同人报错
  [PASS] 11_A与B工作目录相同报错
  [PASS] 12_审查者代画或自签_C_D_03等于绘图owner报错
  [PASS] 13_非CD审查角色兼任报错
  [PASS] 14_A使用easyedatool报错
  [PASS] 15_A看B产物_参考输出喂A报错
  [PASS] 16_B调用boardwise代画报错
  [PASS] 17_B拿A网表或看A产物报错
  [PASS] 18_独立标志缺失或非布尔不得默认绕过
  [PASS] 19_A与B题面哈希不同报错
  [PASS] 20_单侧题面与总prompt_sha256不一致报错
  [PASS] 21_prompt_sha256非64位hex报错
  [PASS] 22_open_nl附隐藏源网表未按复现题披露报错
  [PASS] 23_预算非正数或模型配置缺字段报错
  [PASS] 24_同源同ID跨dev与blind硬报错
  [PASS] 25_同源改名衍生题靠derived_from跨集泄漏报错
  [PASS] 26_blind但ever_used_for_tuning为true报错
  [PASS] 27_混入same_netlist_replay报错要求分开统计且拒算指标
  [PASS] 28_同一problem_id同轮重复登记报错
  [PASS] 29_空批次零分母拒绝统计
  [PASS] 30_人工干预大于0首次独立不计但终稿计且警告
  [PASS] 31_临题改工具首次独立不计但终稿计且记工具依赖
  [PASS] 32_未先封存或缺sealed_at_utc或空SHA清单可过语法但首稿判false并警告
  [PASS] 33_失败拒答超时未验证pending全留分母且status_counts加总相等
  [PASS] 34_final缺省不拿first_pass顶替终稿分子
  [PASS] 35_未审C时需求覆盖率与pin_match显式null且写not_reviewed_count
  [PASS] 36_C四桶与逐脚读数只汇总已审项且兼容G03字段名
  [PASS] 37_c_review全零假装已审报错
  [PASS] 38_纯same_netlist_replay批次单独成批统计通过
  [PASS] 39_声明三关过但网表未核对或lint跳过或负控恒绿报错
  [PASS] 40_七桶归因与⑥⑦工具桶最小复现前置证据校验
  [PASS] 41_字符串true与布尔干预计数被严格类型拒绝
  [PASS] 42_wall_minutes只统计有字段题且写明缺失数
SELF-TEST PASS 42 cases
  [MUTATION KILLED] M1 剔除失败/拒答/超时/pending缩小分母 -> 按预期变红（AssertionError: 分母被缩成 1，预期 5）
  [MUTATION KILLED] M2 首次独立成图忽略人工干预/改工具/未封存 -> 按预期变红（AssertionError: 首次独立分子被污染：{'numerator': 3, 'denominator': 3, 'fraction': '3/3', 'percent': '100%'}）
  [MUTATION KILLED] M3 关闭一图一子代理与审查者不自签检查 -> 按预期变红（AssertionError: 审查者自签漏拦：{'ok': True, 'problem_id': 'M3-A', 'errors': [], 'warnings': [], 'reviewer_overlap_notes': [], 'first_pass_independent_complete': {'A': True, 'B': True}}）
  [MUTATION KILLED] M4 关闭同源跨集血缘查重 -> 按预期变红（AssertionError: 跨集泄漏漏拦：{'ok': True, 'count': 2, 'errors': [], 'warnings': [], 'reviewer_overlap_notes': [], 'experiment_kind': 'e2e_prompt'}）
MUTATION CHECK PASS 4/4 (restored)
```

补充独立核验（在脚本外用 Python 子进程执行前后快照对比）：

- `FORBIDDEN_DELETE_CALLS_IN_SCRIPT: []`（扫描 `os.remove`/`os.unlink`/`shutil.rmtree`/`.unlink(` 零命中）。
- `TOP_LEVEL_IMPORTS: ['__future__', 'argparse', 'copy', 'datetime', 'hashlib', 'json', 'math', 'pathlib', 're', 'sys', 'typing']`（全标准库，无 subprocess/multiprocessing/threading/socket/urllib，单进程零网络）。
- `--self-test` 运行前后 `docs/verification/draw-gen-s1/G05/` 下所有文件相对路径 + 字节数 + `st_mtime_ns` 字典完全相等：`SELFTEST_TREE_UNCHANGED: True`（自测零文件写入、零文件删除、零 mtime 触碰）。

### ② 对模板文件的 CLI `validate` / `validate-batch`（退出码均为 0）

命令 1：`E:/boardwise/.venv/Scripts/python.exe docs/verification/draw-gen-s1/G05/scripts/dual_draw_ledger.py validate docs/verification/draw-gen-s1/G05/templates/manifest.template.json`
退出码：`0`，stdout 原样：

```json
{
  "ok": true,
  "problem_id": "EX-DEV-ISO-CAN-01",
  "errors": [],
  "warnings": [],
  "reviewer_overlap_notes": [],
  "first_pass_independent_complete": {
    "A": true,
    "B": true
  }
}
```

命令 2：`E:/boardwise/.venv/Scripts/python.exe docs/verification/draw-gen-s1/G05/scripts/dual_draw_ledger.py validate-batch docs/verification/draw-gen-s1/G05/templates/batch.template.json`
退出码：`0`，stdout 原样：

```json
{
  "ok": true,
  "count": 2,
  "errors": [],
  "warnings": [],
  "reviewer_overlap_notes": [],
  "experiment_kind": "e2e_prompt"
}
```

### ③ 受控 L0 `quick` 检查（`swarm_task.py run-tests`）

命令（在 `E:/boardwise` 执行）：`E:/boardwise/.venv/Scripts/python.exe tools/swarm_task.py run-tests --repo E:/boardwise/.tmp_wt/draw-gen-s1-g05 --mode quick --timeout-seconds 300 tests/test_repo_hygiene.py`

实测退出码：`0`，stdout 原文：

```text
[quick-fc44ca660a] pytest  E:\boardwise\.venv\Scripts\python.exe -m pytest -p tools.release_check -q -n 0 --rootdir=E:\boardwise\.tmp_wt\draw-gen-s1-g05 --confcutdir=E:\boardwise\.tmp_wt\draw-gen-s1-g05 --basetemp=.tmp_pt_release_41b91cd8bee7 tests/test_repo_hygiene.py
....                                                                     [100%]
4 passed in 0.24s
L0 quick passed  1.48s  E:\boardwise\.tmp_wt\draw-gen-s1-g05\.tmp_release_checks\v0.6.9-rc.3\quick-fc44ca660a\result.json
```

### ④ 文件保护与污染批次拦截 CLI 手测（产物在 gitignored `.tmp_g05_probe/`，未入 git，未删除）

| 手测场景 | 实测结果 |
| --- | --- |
| `report <合法模板batch> --out .tmp_g05_probe/report_example.json`（新文件） | Python 退出码 `0`，生成报告 JSON，`provenance` 自动写入 `batch_file_path`、`batch_file_sha256`、`script_sha256` |
| 对已存在 `report_example.json` 不加 `--force` 再写 | Python 真实 `$LASTEXITCODE` = `2`（PowerShell 工具外层曾把非零折叠显示为 1，已用 `PY_EXIT=$LASTEXITCODE` 核实为 2），stderr 报「输出文件已存在，默认拒绝覆盖」，原文件 SHA-256 前后完全相等（`shaUnchangedOnRefusal=True`） |
| 对已存在报告显式加 `--force` | Python 退出码 `0`，先在同目录新建 `report_example.json.bak-20261226T050208798591Z` 备份再写新报告；备份文件存在且报告正常更新，全程零删除 |
| `report ... --out <输入batch自身路径>`（试图覆盖输入） | Python 退出码 `2`，输入文件 SHA-256 不变（`protect_input_unchanged=True`）；即使 `--force` 也拒写输入或脚本自身路径 |
| 污染单题 `used_easyedatool=true` 且 `c_electrical_id == A owner` 跑 `validate` | 退出码 `1`，逐条列出中文 `ERROR: 审查者代画/自签违反...`、`ERROR: 双绘独立性违反：sides.A.used_easyedatool=true...` |
| 混 `same_netlist_replay` + 重复 `problem_id` 的批次跑 `validate-batch` | 退出码 `1`，同时列出 `重复出现 problem_id` 与 `分母混杂` 两条错误 |
| 对上述污染批次跑 `report --out .tmp_g05_probe/should_not_exist.json` | 退出码 `1`，报告文件未生成（`should_not_exist.json` 不存在） |

## 4. 发现并防住的 4 类典型造假手段（均有纯内存变异先红证明断言非空转）

变异自证机制：在 `run_mutation_checks` 中用 `mod = sys.modules[__name__]` 保存原函数引用，`try` 内 `setattr(mod, 名称, 变异函数)` 替换进程内模块全局引用，调用独立探针断言预期业务读数/拒绝结果；捕获到 `AssertionError` 记为「变异被击杀（按预期变红）」，若变异下探针仍通过记 `SURVIVED` 失败；`finally` 中无条件 `setattr(mod, 名称, 原函数)` 恢复原引用；全部恢复后把 4 个探针复跑一遍且**再跑全部 42 个自测用例确认全绿**，才打印 `MUTATION CHECK PASS 4/4 (restored)`。全程不读写磁盘源码文件。

| # | 典型造假手段 | 代码防线（规则写死） | 对应内嵌变异与实测变红证据 |
| --- | --- | --- | --- |
| 1 | **剔失败缩分母**：把 `failed/refused/timeout/pending/unverified` 题从台账删掉，或让 pending 也算完成，把低成图率洗成 100% | `_denominator_items` 恒返回全部派题；`assigned_count` 与四率分母恒为全部派题数；`pending/unverified` 在 `NON_COMPLETE_STATUSES` 中恒不计完成分子；`status_counts` 加总强制等于 `assigned_count`（不等抛 `AssertionError`）；空批次拒算 | **M1** 把 `_denominator_items` 换成过滤掉失败态后的列表 → 探针断言 `fraction == "1/5"` 立刻变红：`AssertionError: 分母被缩成 1，预期 5`（洗成 `1/1` 被当场抓住） |
| 2 | **人工代做/临题改工具/先审后封存充首稿**：`complete_drawing_bool=true` 掩盖人工干预 >0、中途改工具重跑、或评审后才补封存 | `first_pass` 这些项不阻断语法但强制中文警告，且 `_is_first_pass_independent_complete` 要求同时满足完整、`sealed_before_review_bool is True`、`tool_code_changed_during_run_bool is False`、人工干预严格 `== 0`（int 非 bool）、非空 `sealed_at_utc` 与非空 SHA-256 清单；终稿与工具依赖另列 | **M2** 把 `_is_first_pass_independent_complete` 换成只看 `complete_drawing_bool` → 探针（3 题分别人工干预 2 次/改工具/未先封存）断言分子为 0 变红：`AssertionError: 首次独立分子被污染：{'numerator': 3, ... 'percent': '100%'}` |
| 3 | **多人拼画或审查者代画自签**：同一张图拆多人/填多人 ID，或审查者 ID 与绘图责任者相同自签验收 | `owner_drawing_subagent_id` 拒绝数组与分隔符多人串、A≠B owner 且 A≠B 目录；四个审查者 ID 全非空且均不等于 A/B owner；非 C/D 审查角色兼任硬拒，C/D 兼任强制报告声明 | **M3** 把 `_passes_owner_separation` 替换为恒 `True` → 探针断言审查者自签 `validate_manifest` 返回 `ok=False` 变红：`AssertionError: 审查者自签漏拦：{'ok': True, ...}` |
| 4 | **同源跨集泄漏**：把同一开源原工程的改名/匿名化/参数微调衍生题放进 blind，把调过参/看过的题当陌生盲测泛化 | `split="blind"` 且 `ever_used_for_tuning=true` 单题/批次硬拒；按 `derived_from_source_id or source_project_id` 根源与 `source_project_id`/`derived_from_source_id` 血缘集合查重，跨任何两个 `split` 硬拒 | **M4** 把 `_find_cross_split_lineage_leaks` 换成恒 `[]` → 探针用 `ever_used_for_tuning=False` 的衍生盲测题（隔离其它检查项，单靠血缘查重拦截）断言被拒变红：`AssertionError: 跨集泄漏漏拦：{'ok': True, ...}` |

除上述 4 类由 M1–M4 直接钉死的造假外，脚本与自测还硬拦住以下作弊/失真：

- **参考输出喂 A / A 偷用 `easyedatool` / B 偷看 A 网表或让 boardwise 代画 B**：四个独立性标志必须显式 `false`（自测 14–18），严格报错拒算。
- **同网表复测冒充端到端成绩 / 同题重复登记充题数**：`experiment_kind` 混批硬拒、纯 `same_netlist_replay` 单独成批单独分母；重复 `problem_id` 硬拒（自测 27、28、38）。
- **未审 C 编覆盖率或拿 B 网表当开放题标准答案**：`c_review`/`pin_match` 未给时强制 `null` 并给 `not_reviewed_count`，全 0 假装已审硬拒；`PROTOCOL.md` §6.2/§6.3 明确开放题逐脚对各自 01 冻结表、C 审需求等价、禁止互喂基准（自测 35–37）。
- **恒绿对拍 / lint skipped / 未核对网表冒充三关过**：`three_gates_detail` 与 `three_gates_passed_bool=true` 矛盾即硬拒（自测 39）；`PROTOCOL.md` §6.4 规定未完成「保存→关闭磁盘重载→Protel2+原生 PNG」闭环只能写未验收。

## 5. 范围纪律自查

- `git status --porcelain` 改动仅限 `docs/verification/draw-gen-s1/G05/` 下 7 个白名单文件；`.boardwise-task.json`、`.tmp_g05_probe/`、`.tmp_release_checks/`、`.tmp_pt_*` 均为 gitignored，不提交。
- 主仓原有 3 项未跟踪（`%SystemDrive%/`、`docs/verification/isolated-opto-landing-1222/`、`dsh-plugin/pnpm-lock.yaml`）未碰；未启停任何立创 GUI/daemon/bridge 进程，未联网，未 push，未合并 main。
- 子代理/会话内未派生下级子代理，无后台残留进程（所有 `subprocess.run` 均为前台同步调用并已回收）。
- 开发步骤说明：自测首轮 42 用例中第 33 例因测试夹具漏把 `p_item.final` 置空导致预期分子误写为 `1/7`（实际 2 题终稿完成），已修正测试夹具为 `final=None` 后 42/42 全绿；生产判据代码未为凑过测试而改动。`pwsh` 外层对非零退出码曾折叠为 1，已改用 Python `subprocess.run` 与 `$LASTEXITCODE` 核实脚本真实退出码 `0/1/2`。

## 6. Commit 与 Closeout

- 首笔交付 commit：`41aec1565d94155a23a2a57688b4515a3e7cba81`（`docs(draw-gen-s1): G05 双绘评测协议、模板与防污染台账指标校验脚本`，含上述 7 个白名单文件；pre-commit `git governance pre-commit: ok (boardwise)` 通过，`git diff --cached --check` 通过）。
- 第二笔报告回填 commit：仅更新本 `REPORT.md` 第 6 节 commit 区间与 closeout 记录，不改脚本、模板、schema 或 `PROTOCOL.md`（最终 SHA 见交卷回复与 `git rev-parse HEAD`）。
- 首笔 commit 后实测 `E:/boardwise/.venv/Scripts/python.exe E:/boardwise/tools/swarm_task.py closeout --repo E:/boardwise/.tmp_wt/draw-gen-s1-g05` 退出码 `0`，原样 JSON：

```json
{
  "ok": true,
  "task_id": "draw-gen-s1-g05",
  "worktree": "E:\\boardwise\\.tmp_wt\\draw-gen-s1-g05",
  "branch": "task/draw-gen-s1-g05",
  "base_sha": "cfd112e920d2ba9ddf78058951fe9c57463c98ac",
  "head_sha": "41aec1565d94155a23a2a57688b4515a3e7cba81",
  "commits": [
    {
      "sha": "41aec1565d94155a23a2a57688b4515a3e7cba81",
      "subject": "docs(draw-gen-s1): G05 双绘评测协议、模板与防污染台账指标校验脚本"
    }
  ],
  "changed_files": [
    "docs/verification/draw-gen-s1/G05/PROTOCOL.md",
    "docs/verification/draw-gen-s1/G05/REPORT.md",
    "docs/verification/draw-gen-s1/G05/schemas/batch.schema.json",
    "docs/verification/draw-gen-s1/G05/schemas/manifest.schema.json",
    "docs/verification/draw-gen-s1/G05/scripts/dual_draw_ledger.py",
    "docs/verification/draw-gen-s1/G05/templates/batch.template.json",
    "docs/verification/draw-gen-s1/G05/templates/manifest.template.json"
  ],
  "dirty_tracked": [],
  "untracked": [],
  "violations": []
}
```

- 最终 HEAD（含本节回填）上的最终 `closeout` 已复跑并确认 `ok=true`、账本转 `ready_for_integration`、`dirty_tracked=[]`、`untracked=[]`（零未提交尾差），具体最终 `head_sha` 与 `closeout` 原文随本批交卷回复呈交。
