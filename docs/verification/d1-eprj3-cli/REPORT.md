# D1-CLI 验收报告：`boardwise draw eprj3` 离线子命令组（集成锁批）

- 任务：`d1-eprj3-cli`（builder）；worktree `E:\boardwise\.tmp_wt\d1-eprj3-cli`；分支 `task/d1-eprj3-cli`。
- `base_sha`：`9271abdcf0c3d0c8ac5b5485bfaae696e05bdca2`（开工时与本地 `main` 一致，工作树干净）。
- 公开合同与兼容矩阵 / negative control：同目录 [CONTRACT.md](CONTRACT.md)。
- Commit 结构：`base_sha` 之上两个 commit——① `bb14a4369fe22975971cd2f9a4049535f7625db3`（代码、parser、薄 handler、`eprj3gen.render_esch2_text`、测试、官方 `v1.json` 重生成、`docs/draw.md`/`docs/draw-agent-assets.md` 原位更新与 `CONTRACT.md`）；② 紧随其后的 `docs/verification/d1-eprj3-cli/REPORT.md` 证据文档提交（最终 HEAD SHA 以 `closeout` 返回的 `head_sha` 与交卷回复为准，避免在文件内自引用哈希）。
- 全程设置 `BOARDWISE_NO_AUTO_DAEMON=1`，未连接、未查询、未杀死 61190 上的 daemon；所有测试内的 `.esch2`/JSON 只写 pytest `tmp_path`（由 `run-tests` 落在 gitignored 的 `.tmp_pt_release_*` 下），未读 `E:\LC Project` 或 `evidence/` 真实工程。

## 1. 交付命令树与退出码合同

`draw` parser choices 在 `'preflight'` 之后末尾追加 `'eprj3'`；`cli.DRAW_COMMANDS` 在 `'preflight'` 之后末尾追加 `'eprj3': _cmd_draw_eprj3`。`eprj3` 下恰好 4 个子命令，顺序固定：

1. `audit-page <page.esch2>`：调 `eprj3gen.audit_esch2_page`，可选 `--expected-nets` / `--expected-nc` / `--sheet-attrs`（均为 JSON 文件路径，不传则传 `None` 走模块默认解析）。`--json <path>` 写完整未改键的 `boardwise.eprj3Gate1Audit/1`。退出码 `ok=True` → `0`，`ok=False` → `1`；文件不存在/JSON 损坏或形状不对（`--expected-nets` 非 dict[str, list]、`--expected-nc` 非 list、`--sheet-attrs` 非 dict）/`--json` 写失败 → stderr 具名报错返回 `2` 无 traceback。不给 `--expected-nets` 时 `summary.expectedNetlistChecked` 为 `false`（stdout 同步打印 `expectedNetlistChecked=False`）。
2. `sync-flags <page.esch2>`：调 `eprj3gen.sync_flag_name_attr`；**只有必填 `--out <new.esch2>`，无 `--in-place`**。`--out` 解析后等于输入（`Path.resolve()` + `os.path.normcase`）→ exit `2` 且输入字节不变。仅当 `result["ok"]` 为 `True` 时经同目录临时文件 + fsync + `os.replace` 原子写出新 `.esch2` 文本（`eprj3gen.render_esch2_text(result)` 取 `_emit` 产出的文本）；`ok=False`（`page-missing` / `multiple-pages` 等）不写 `--out` 并 exit `1`。`skipped`（旋转/镜像/未知类/缺 Name 行）具名列出 `reason` 不使 `ok` 失败。`--json` 写 `boardwise.eprj3FlagSync/1` 去掉内嵌 `"text"` 后的报告并加 `"out"`（未写时 `null`），含 `summary`（checked/updated/unchanged/skipped）、`changes`、`skipped`、`issues`、`notes`。
3. `grid-audit <page.esch2>`：只读调 `eprj3gen.audit_grid5`，绝不修改或新建 `.esch2`；`--json` 写完整 `boardwise.eprj3Grid5Audit/1`；`ok=True` → `0`，`ok=False`（有 `off-grid-5` 或文档头错误）→ `1`，坏输入/IO → `2`。
4. `snap-grid <page.esch2>`：调 `eprj3gen.snap_to_grid5`，必填 `--out` 且同样拒绝 `--out == 输入`（exit `2` 字节不变）。`ATTR.parentId`、标签 `value` 与网名归属不变（测试逐 ATTR 对拍 `key/parentId/value` 并用 `audit_esch2_page` `summary["nets"]` 前后全等验证）。退出码与 `--json` 规则同 `sync-flags`（报告 schema 为 `boardwise.eprj3Grid5Audit/1`，含 `changes` 改动明细与 `summary.changedFields`/`changedRecords`）。

所有 4 个子命令额外拒绝 `--json` 与 `--out` 或输入 `page` 同路径（exit `2`），防止 JSON 覆盖 `.esch2`。

### `--json` 与父 `draw` 选项兼容处理

- 核对源码确认父 `draw` parser **没有** `--json`（父选项仅 `--from/--spec/--golden/--yes/--screenshot/--overrides/--render/--solver/--naming/--port-meta/--library`）。
- 按项目 `draw lint` / `draw compile` / `draw preflight` 的原样惯例，子命令 `--json` 一律注册为 `--json, dest="json_path", metavar="PATH"`：放在子命令后（如 `boardwise draw eprj3 audit-page p.esch2 --json out.json`）解析到 `args.json_path`，`_parent_draw_seen` 为空，不触发 `_parent_draw_options_given` 拒绝。
- `boardwise draw --json out.json eprj3 audit-page ...`（放在 `eprj3` 前）因父 `draw` 无 `--json`，由 argparse 以 `SystemExit(2)` 拒绝且不生成文件（已写测试钉住）；父遗留选项误用（如 `draw --render x.svg eprj3 audit-page ...`）则由 `dispatch_draw` 明确返回 `2` 并打印 `"never reach the subcommand"`（测试钉住 `_SUBCOMMAND_OWN_PARENT_OPTIONS["eprj3"] == ()`）。

### 层、import 与复用纪律

- `commands/draw.py` 只加纯 argparse 的 `register_eprj3_parser(draw_sub)` 与 `_SUBCOMMAND_OWN_PARENT_OPTIONS` 的 `"eprj3": ()` 条目，**未新增任何包内 import**（保持 `test_540_cli_draw.py:68` 钉住的 `{engines/generate.py, core/portmeta.py}` 白名单，`test_540_cli_draw.py` 10 passed 实证）。
- `cli.py`（owner `assembly`）在 handler 内 `from .engines import eprj3gen` 并以模块属性方式调用（保留 monkeypatch 可观察面），文件 IO / 退出码映射在薄 handler，不在 handler 写几何、连通或标签算法，也不手写 `.esch2` 正则序列化。
- `eprj3gen.py` 只新增公开薄导出 `render_esch2_text(payload)`（18 行纯插入，含 `__all__` 一项）直接返回 `_emit` 产出的 `payload["text"]`，对非文本结果抛 `TypeError`；原公开函数签名与语义零改动（`test_eprj3gen.py` 原 19 个测试函数全绿，加 3 个新测试共 `22 passed`）。

## 2. `contracts/cli/v1.json` 官方重生成与 diff 范围核查

- 执行命令（`workdir=<worktree>`，`PYTHONPATH=<worktree>\src`，`BOARDWISE_NO_AUTO_DAEMON=1`）：
  `E:\boardwise\.venv\Scripts\python.exe -m tools.cli_contract --write` → exit `0`，输出 `E:\boardwise\.tmp_wt\d1-eprj3-cli\contracts\cli\v1.json`。未手编 JSON。
- 重生成前基线 `v1.json` SHA-256：`102313a31db466949f0ab8e3ca4a0c696dc2d3c86e3054e228e75483f5666a6d`。
- 用 Python 结构对比脚本（`.tmp_d1cli/check_contract_diff.py`）递归断言，输出原文：
  - `CONTRACT_DIFF_CHECK: PASS`
  - `Top-level commands unchanged in names/order and byte-equal subtrees (all except draw).`
  - `exitCodes and errorCodes blocks byte-equal.`
- 差异点精确清单（仅 2 处）：
  1. `parser.actions[subparsers].choices.draw.help`（`draw` 自身的 usage/help 渲染文本加入 `eprj3`；`draw` 的 `prog`/`description`/`epilog`/`helpWidth` 均未变）；
  2. `parser.actions[subparsers].choices.draw.actions[subparsers].choices` 末尾新增键 `"eprj3"` 子树（既有 11 个 `draw` 子命令子树逐个 dict 相等，`draw` 非 subparsers action 行全部 dict 相等，根 subparsers 其它字段全部相等）。

## 3. 测试实测命令与原始汇总行（L0/L1，全部经 `tools/swarm_task.py run-tests`）

统一命令形式（`workdir=<worktree>`，`BOARDWISE_NO_AUTO_DAEMON=1`）：
- L1：`E:\boardwise\.venv\Scripts\python.exe tools\swarm_task.py run-tests --repo E:\boardwise\.tmp_wt\d1-eprj3-cli --mode focused <测试文件>`
- L0（变异用）：同上，`--mode quick tests/test_draw_eprj3_cli.py`。

### 基线读数（改代码前）

- 首次 7 文件合批 `--mode focused`：`137 passed in 55.04s`（注意 `release_check.py` 打印的命令横幅只显示首目标 `tests/test_eprj3gen.py`，但 `.tmp_release_checks/.../result.json` 的 `steps[0].command` 与 `pytest.passed` 证明实际传了全部 7 个文件，合计 `19+10+43+19+7+16+23 = 137`）。
- 逐文件复核基线：`test_540_cli_draw` `10 passed`、`test_540c_contracts` `43 passed`、`test_565f_cli_contract` `19 passed`、`test_dsh_plugin_sync` `7 passed`、`test_owner_rules` `16 passed`、`test_agent_governance` `23 passed`、`test_doc_claims` `119 passed, 2 skipped`、`test_doc_wave1_pins_cleanup` `8 passed`；`test_eprj3gen` 单文件原 19 个测试函数为 `19 passed`。
- **基线既有红**：`tests/test_652_draw_explain.py` 在改动前即为 `1 failed, 25 passed in 1.54s`（round `focused-332a1c42ba`），红项为 `tests/test_652_draw_explain.py::test_the_draw_module_imports_only_the_shared_two`（断言 `commands/reviewnet.py` 的 import 集合多了 `engines/protection.py`、`parsers/enet.py`，归此前合入 `main` 的批，本批未碰 `reviewnet.py`，不在白名单）。

### 实现后逐文件 L1 `focused`（串行单进程，日志 `.tmp_d1cli/l1_per_file.log`；变异后源码已 SHA-256 核对还原到同一内容）

| 文件 | 退出码 | 原始汇总行 |
|---|---:|---|
| `tests/test_draw_eprj3_cli.py` | 0 | `29 passed in 0.76s` |
| `tests/test_eprj3gen.py` | 0 | `22 passed in 0.19s` |
| `tests/test_540_cli_draw.py` | 0 | `10 passed in 0.32s` |
| `tests/test_540c_contracts.py` | 0 | `43 passed in 1.28s` |
| `tests/test_565f_cli_contract.py` | 0 | `19 passed in 0.51s` |
| `tests/test_dsh_plugin_sync.py` | 0 | `7 passed in 5.23s` |
| `tests/test_doc_claims.py` | 0 | `120 passed, 2 skipped in 4.10s` |
| `tests/test_owner_rules.py` | 0 | `16 passed in 9.64s` |
| `tests/test_agent_governance.py` | 0 | `23 passed in 30.34s` |
| `tests/test_doc_wave1_pins_cleanup.py` | 0 | `8 passed in 5.19s` |
| `tests/test_layer_rules.py` | 0 | `9 passed in 19.73s` |
| `tests/test_652_draw_explain.py` | 1 | `2 failed, 24 passed in 1.52s`（见下方白名单外红项披露） |

此外跑过一次 11 个非 `test_652` 文件的合批 L1（`focused-6b9d7f3619`）用于初轮联调（当时 `docs/draw.md` 行数超限与文档措辞未收，随后修复并逐文件复测全绿如上表）。`test_540_cli_draw.py` 的新增断言确认 `list(draw.choices)` 与 `list(cli.DRAW_COMMANDS)` 末尾追加 `'eprj3'` 后精确匹配，`islands` `['propose','apply']` 断言原样未动。

### 白名单外红项清单（交 Integrator 处理，Worker 未越界改文件）

文件 `tests/test_652_draw_explain.py` **不在** `.boardwise-task.json` 的 `allowed` 内。当前 `2 failed, 24 passed`：

1. `tests/test_652_draw_explain.py::test_the_draw_module_imports_only_the_shared_two` — **基线既有红**（见基线读数，与本批无关，原因为 `commands/reviewnet.py` import 白名单外模块）。
2. `tests/test_652_draw_explain.py::test_explain_is_a_real_draw_subcommand_in_the_frozen_order`（第 71、74 行） — **白名单外硬编码尾序钉，与本批任务书强制要求的「末尾追加 `eprj3`」在数学上互斥**：
   - 第 71 行旧断言原文：`assert list(draw.choices)[-2:] == ["explain", "preflight"]`（实测抛 AssertionError 于本行）。
   - 第 74 行旧断言原文：`assert list(cli.DRAW_COMMANDS)[-2:] == ["explain", "preflight"]`（第 71 行通过后同因失败）。
   - 本批后的真实新值：`list(draw.choices)[-2:] == ["preflight", "eprj3"]` 且 `list(cli.DRAW_COMMANDS)[-2:] == ["preflight", "eprj3"]`；末尾三个元素为 `list(draw.choices)[-3:] == ["explain", "preflight", "eprj3"]`。第 75 行 `set(cli.DRAW_COMMANDS) == set(draw.choices)` 保持绿（已在本文件 24 passed 内实证通过）。
   - 建议 Integrator 最小修钉（须由有该文件权限的 Integrator 执行）：将第 71、74 行分别改为 `assert list(draw.choices)[-3:] == ["explain", "preflight", "eprj3"]` 与 `assert list(cli.DRAW_COMMANDS)[-3:] == ["explain", "preflight", "eprj3"]`，或按仓库惯例改钉 `[-2:] == ["preflight", "eprj3"]`。

## 4. 变异验证（3 组独立变异，cp/`shutil.copy2` 备份 + SHA-256 恢复）

变异脚本 `.tmp_d1cli/run_mutations.py`（M1/M2）与 `.tmp_d1cli/run_m3.py`（M3，单次独立执行），均只改生产源码不改测试；结果 JSON 落 `.tmp_d1cli/mutations_result.json` 与 `.tmp_d1cli/mutations_M3_result.json`。运行级别均为 `--mode quick tests/test_draw_eprj3_cli.py`。

### M1：删除/旁路 `--out == 输入` 同路径覆盖保护

- 变异点：`src/boardwise/cli.py` `_eprj3_validate_io_paths` 中 `if out_arg is not None and _eprj3_same_path(Path(out_arg), page_path):` 改为 `if False:`。
- 变异下原始汇总行：`3 failed, 26 passed in 5.51s`（rc=1）。变红 nodeid：
  - `tests/test_draw_eprj3_cli.py::test_sync_flags_and_snap_grid_refuse_out_equal_input_and_keep_bytes[exact]`
  - `tests/test_draw_eprj3_cli.py::test_sync_flags_and_snap_grid_refuse_out_equal_input_and_keep_bytes[dot_alias]`
  - `tests/test_draw_eprj3_cli.py::test_sync_flags_and_snap_grid_refuse_out_equal_input_and_keep_bytes[relative_alias]`
- 变异下仍绿的断言（26 passed）：`--json` 与 `--out`/输入碰撞拒绝（位于 `if json_arg:` 独立分支，故 `test_sync_flags_refuses_json_colliding_with_out_or_input` 仍绿）、`audit-page` 全部退出码与参数校验、`sync-flags`/`snap-grid` 的正常写出与 `module_refusal`（`ok=False` 分支独立，仍不写 `--out`）、缺 `--out` argparse exit 2、`parentId` 归属检查。
- 还原证明：`shutil.copy2` 从备份还原后 SHA-256 与变异前完全一致：`531a3c3efb8fd311509ca3b9df4c3538c442fae812f38f9ffecfd690e3b89b4e`；还原后同一命令 `29 passed in 5.56s`。

### M2：`audit-page` 在 `ok=False` 时假通过恒返回 0

- 变异点：`src/boardwise/cli.py` `_cmd_draw_eprj3_audit_page` 末尾 `return 0 if result["ok"] else 1` 改为 `return 0`（只在 `_cmd_draw_eprj3_audit_page` 函数切片内替换，计数断言恰好 1 处）。
- 变异下原始汇总行：`4 failed, 25 passed in 5.49s`（rc=1）。变红 nodeid：
  - `tests/test_draw_eprj3_cli.py::test_audit_page_explicit_sheet_attrs_fixes_unreadable_declared_size`
  - `tests/test_draw_eprj3_cli.py::test_audit_page_expected_nc_connected_pin_fails_exit_1`
  - `tests/test_draw_eprj3_cli.py::test_audit_page_missing_pin_netlist_mismatch_exit_1_and_issue_code_in_json`
  - `tests/test_draw_eprj3_cli.py::test_audit_page_title_block_intrusion_exit_1`
- 变异下仍绿的断言（25 passed）：`audit-page` 的干净页 `ok=True` exit 0 路径、无期望网表 `expectedNetlistChecked=False`（页面本身 `ok=True`）、文件/JSON 损坏 exit 2 与形状错误 exit 2（走 `_Eprj3CliInputError`，不经 `ok` 分支）、`--json` 子命令后位置与父 `--json` SystemExit(2)、父 `--render` 拒绝 exit 2；所有 `sync-flags`/`grid-audit`/`snap-grid` 测试（只改了 `audit-page` handler 内 return，未动其它 handler）。诚实说明：上述 4 条红测试因先断言 `code == 1` 在首行即失败，其后的 `--json` issue code 断言在该变异下未执行到（由 M1/正常 L1 绿运行覆盖这些 JSON 内容断言）。
- 还原证明：还原后 SHA-256 同为 `531a3c3efb8fd311509ca3b9df4c3538c442fae812f38f9ffecfd690e3b89b4e`；还原后同一命令 `29 passed in 5.43s`。

### M3：`snap-grid` 破坏 `ATTR.parentId` 归属（模拟顺手改 `parentId` 的回归）

- 变异点：`src/boardwise/engines/eprj3gen.py` `snap_to_grid5` 写坐标后追加 `if rec.type == 'ATTR': rec.body['parentId'] = ''`（只动被归整触碰的 ATTR）。
- 第一次 M3 脚本因把 `\u0022` 写进 Python **bytes** 字面量（bytes 不支持 `\u` 转义）导致目标模块 SyntaxError、pytest 收集失败（rc=2、`0` 用例执行，`29` 用例未跑）——该次不计为有效断言变异；当次即通过备份 `shutil.copy2` 还原并实测 `29 passed in 0.79s`（SHA `7bde0908...` 一致），随后用纯 ASCII 引号重写 M3 独立跑出下述有效读数。如实披露此次脚本错误重试（共 1 次无效重试）。
- 有效变异下原始汇总行：`3 failed, 26 passed in 0.84s`（rc=1）。变红 nodeid：
  - `tests/test_draw_eprj3_cli.py::test_snap_grid_normalizes_coords_preserves_parentId_and_nets_and_passes_grid_audit`
  - `tests/test_draw_eprj3_cli.py::test_snap_grid_output_differs_only_in_grid_covered_fields`
  - `tests/test_draw_eprj3_cli.py::test_full_offline_postprocess_chain_sync_then_snap_then_audit`
- 端到端因果证据：变异下 `snap-grid` 自身仍打印 `ok=True` 并返回 `0`（模块只承诺网格字段），但写出的页 `audit-page` 报 `[warning] label-unbound VCC`、`[error] net-member-mismatch VCC: missing ['R1.1', 'R2.1'], extra []`——直接证明「只信 `snap-grid` exit 0 不够，`parentId` 逐 ATTR 与 `nets` 回验断言承重」。
- 变异下仍绿的断言（26 passed）：所有 `sync-flags` 测试、`grid-audit` 独立测试、`audit-page` 独立测试、`--out == 输入` 拒绝测试、`--json` 碰撞与路径参数测试。
- 还原证明：还原后 SHA-256 与变异前完全一致：`7bde0908c2305d3179b42fdf1606c0a6a59b890d425b3dfd17d7ccc8808a822f`；还原后同一命令 `29 passed in 0.77s`。另在还原后用 PowerShell `Get-FileHash` 复核当前 `cli.py` 与 `eprj3gen.py` SHA 仍等于上述两值，确认无残留变异。

## 5. 未接 CLI 的模块函数与 `dsh-plugin` 不跟理由

- **本批未接 CLI 的模块函数**：`ensure_flag_library_blocks`（需要调用方提供真实 `SYMBOL`/`DEVICE` 前缀库文档与块来源，模块不猜 UUID）与 `plan_label_placement`（输入是结构化 `requests` 阶梯，输出只是 placement 计划字典、不写回页）。二者留给有真实 manifest/请求消费方的后续独立批，不在本 CLI 集成锁内顺手扩大承诺（已写入 `docs/draw.md` 与 `docs/draw-agent-assets.md`）。
- **`dsh-plugin` 不跟理由**：① 本批任务书 `allowed` 明确禁触 `dsh-plugin/**`；② 本批 4 个子命令是对 `.esch2` 页文件的离线 Python CLI 薄壳，不对应 `boardwise_draw_*` 五个受工具门守卫的 DSH 绘制工具或 `workflow` 工具合同；③ `tests/test_dsh_plugin_sync.py` 实测 `7 passed in 5.23s`，证明现有 DSH 工具/插件同步面与 CLI 变更无漂移，无需也不允许在本批改 DSH 工具面。

## 6. 集成锁与回退说明

- 纯增量证明（`git diff --numstat <base_sha>..<commit A>`）：`src/boardwise/cli.py` `282 0`、`src/boardwise/engines/eprj3gen.py` `18 0`、`tests/test_540_cli_draw.py` `6 0`、`tests/test_eprj3gen.py` `65 0`、`tests/test_doc_claims.py` `61 0`（**全部 0 删除行**，既有函数/测试/断言一行未删改）；`src/boardwise/commands/draw.py` 仅 `_SUBCOMMAND_OWN_PARENT_OPTIONS` 单行字典展开为多行并加 `"eprj3": ()` 加文件末尾 `register_eprj3_parser`；`docs/draw.md` `6 1`（1 删 1 增为速查表计数行原位改写，另净增 4 行小节 + 1 空行，总行数 595 → 600，满足 `<=600` 双防暴涨棘轮）。
- 回退方式：对分支上本批 commit 做 `git revert`（由 Integrator 决定）即可完整撤回 `draw eprj3` 命令面与 `v1.json` 子树；`render_esch2_text` 为独立纯新增函数，不依赖任何旧代码改动。

## 7. 开发过程自纠、预算与纪律记录

- 预算：租约 4h，实际用时约 30 分钟，未超步数/时间预算；按约执行 `swarm_task.py heartbeat` 心跳，租约有效。
- 白名单纪律：只改 `.boardwise-task.json` `allowed` 内文件；只 `git add <具体文件>`（从不 `-A`/`.`，不提交 `.boardwise-task.json` 与任何 `.esch2`），未用 `checkout --`/`restore`/`reset --hard`/`clean`/`stash`/`merge`/`rebase`/`push`/`--no-verify`；未删除任何文件（临时探针/备份/日志全部留在 gitignored 的 `<worktree>\.tmp_d1cli\`）。
- 开发期自纠披露（均已在提交前闭环验证，未带入交付缺陷）：
  1. `eprj3gen.py` 首次插入 `render_esch2_text` 时因读取锚点切片过短落在 `@dataclass class _View` 类体内部，首轮新测试立即暴露 `_View` 未生成 dataclass `__init__`；随即用完整 `_View` 块恢复原样并把函数移到 `_view` 之后的顶层位置，原 `test_eprj3gen.py` 19 个测试全绿。
  2. 首次更新 `docs/draw.md` 时误用 `read`（默认字节上限截断了长段落）读回内容再 `write`，导致文件后半被截断；当次立即用开工时落盘的完整基线备份 `Copy-Item` 恢复（PowerShell 复制，非 `git restore`），改用 `tools.edit` 精确锚点替换，最终 `git diff --numstat` 对 `base_sha` 仅 `6 1`（净 +5 行），零旧正文丢失。
  3. 初轮合批 L1 发现 `docs/draw.md` 行数硬上限 600（基线 595 行）与资产行「尚未接 CLI」子串撞负断言两处，随后压缩文档到 600 行内并精确化措辞/断言后逐文件 L1 复测全绿；未改动任何治理测试或阈值。
