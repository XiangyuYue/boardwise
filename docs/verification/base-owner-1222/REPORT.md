# base-owner-1222 — v0.6.8 A 组 owner 清单基线红清理

任务 worktree：`E:\boardwise\.tmp_wt\base-owner-1222`；分支 `task/base-owner-1222`；
`base_sha=7a7970fec5a8bf116164887214104c87708dea3f`。

## 结论

A 组 3 个红节点（`test_owner_manifest_covers_the_two_command_modules`、
`test_owner_manifest_covers_review_commands`、`test_owner_manifest_covers_the_final_command_modules`）
的根因是三个 540 命令模块锚点把清单总行数硬编码成过时的 `195`，同时没有为 P2 新增的 4 个
draw 模块写显式 owner 断言。真实清单与磁盘完全一致（199 个键 = 199 个 `.py` 文件），
多出的 4 个是 `engines/directlabels.py`、`engines/fixedjunctions.py`、
`engines/lockframes.py`、`engines/pageimport.py`，均由 `ca5cf37` 作为 draw 模块加入，
清单 owner 正确。因此修的是测试期望，不是清单。

最终改动：

- `tests/test_540_cli_draw.py`
- `tests/test_540_cli_review.py`
- `tests/test_540_cli_shared.py`
- 新增本报告 `docs/verification/base-owner-1222/REPORT.md`

`contracts/module-owners.json` 未改；`src/**` 未改；`tests/test_owner_rules.py` 未改；
`contracts/` schema 未改。三个测试文件各 `+7/-1`：加 2 行来源注释、4 行新模块显式 owner 断言、
把 `assert len(data["modules"]) == 195` 改为 `== 199`。

## 诊断证据

### 清单 vs 磁盘

诊断脚本只读运行于本 worktree；设置 `$env:PYTHONPATH='E:\boardwise\.tmp_wt\base-owner-1222\src'`，
并确认 `boardwise.__file__ = E:\boardwise\.tmp_wt\base-owner-1222\src\boardwise\__init__.py`
（`in_worktree: True`）。输出原文见 `.tmp_base_owner_1222/diagnose_manifest.out.txt`。

- `top_keys: ['schema', 'batch', 'note', 'owners', 'modules']`
- `manifest_count: 199`，`disk_count: 199`
- `in_manifest_not_disk: []`；`on_disk_not_manifest: []`；`exact_equal: True`
- owner 计数：`assembly=12`、`shared=61`、`draw=55`、`review=71`（合计 199）

`contracts/module-owners.json` 的合法 owner 为 `shared`/`review`/`draw`/`assembly`。
`tests/test_owner_rules.py` 的规则是：`shared` 只能 import `shared`；`review` 可 import
`shared`/`review`；`draw` 可 import `shared`/`draw`；`assembly` 可 import 任意 owner；
`LEGACY_EDGES = frozenset()`，当前不允许任何跨 owner 例外。其 `test_owner_rules.py`
已要求清单覆盖全部治理文件：`test_every_module_has_exactly_one_owner` 双向比较
`set(PATHS)` 与 `set(owners)`，`test_the_scan_sees_the_package` 断言
`len(PATHS) == 199`（并注释了 “P2: four offline drawing modules in addition to the previous 195”）。
它本就不把清单总数硬编码成 195，因此它没有红；只有三个 540 命令锚点还停留在 195 且未断言
这 4 个新模块的 owner。

### 4 个新增模块

| 模块 | 磁盘存在 | 清单 owner | 引入提交 | 语义 / import 一致性 |
|---|---|---|---|---|
| `engines/directlabels.py` | 是 | `draw` | `ca5cf37` | 495 行，offline pin-tip net label 方案；只 import `core/layoutplan.py`(draw)、`engines/layoutgeometry.py`(draw) |
| `engines/fixedjunctions.py` | 是 | `draw` | `ca5cf37` | 571 行，显式固定 T junction 离线方案；只 import `core/layoutplan.py`(draw)、`engines/moveblock.py`(draw) |
| `engines/lockframes.py` | 是 | `draw` | `ca5cf37` | 87 行，`userLocks` 坐标帧转换；只 import `core/layoutplan.py`(draw)、`core/presentationspec.py`(draw) |
| `engines/pageimport.py` | 是 | `draw` | `ca5cf37` | 1115 行，P2d 原理图页导入为 `LayoutPlan`；9 个包内 import 全为 shared/draw（`core/circuitspec.py`、`core/symbolprofile.py`、`engines/v4circuitspec.py`、`parsers/epru_stream.py`、`parsers/schematic.py` 等） |

证据：

- 对每个模块执行 `git log --oneline -S "<模块路径>" -- contracts/module-owners.json`
  与 `git log --oneline -- "src/boardwise/<模块路径>"`，全部唯一指向
  `ca5cf37 feat(draw): verify offline layout edits and replay source pages`。
- 完整提交：`ca5cf373e78b2877ae921261532b70fba0173e17`，2026-12-18 16:04:52 +0800，
  作者 `xianyuyijinban`；`git show --stat ca5cf37` 显示同时新增这 4 个源码文件并在
  `contracts/module-owners.json` 中新增这 4 条 `"draw"` owner 行。
- `ca5cf37^` 清单 193 行；`ca5cf37` 清单 197 行（新增 4 条 draw，且该分支当时暂时缺少
  `engines/pcbspacing.py`、`engines/reviewsafety.py`）；合并提交 `7e99c04` 把两条 review
  条目补回，HEAD 为 199 行。因此相对测试中过时的 195 行期望，多出的正是这 4 个 draw 模块。
- 用 `test_owner_rules._imports_of()` 逐模块扫描：4 个模块的 owner 均为 `draw`，
  各自 import 目标的 owner 全部落在 `ALLOWED["draw"] = {"shared", "draw"}` 内，`foreign=[]`。
- JSON 的 `modules` 键即路径字典键，结构上不存在重复键；集合比较也证明无重复/幽灵。

### 其它引用/断言

`tests/` 下只有上述三个文件断言 `len(data["modules"]) == 195`（grep `module-owners`、
`== 195`、`== 199`）；未找到别的文件断言清单总数。`tests/test_owner_rules.py` 断言的是
磁盘模块数 `len(PATHS) == 199`，另有 `tests/test_doc_wave1_arch_cleanup.py` 断言文档里的
“199 modules / 61 shared / 71 review / 55 draw / 12 assembly” 表述，均与现状一致。
其它引用 `contracts/module-owners.json` 的测试只查具体模块 owner，不查总数；清单未改，
且已实际跑过（见测验记录），无连带红。

## 修复内容

`contracts/module-owners.json` 的 199 条均为磁盘真实文件、归属语义与 import 约束一致，保留不改。
三个测试函数分别补上：

```python
assert data["modules"]["engines/directlabels.py"] == "draw"
assert data["modules"]["engines/fixedjunctions.py"] == "draw"
assert data["modules"]["engines/lockframes.py"] == "draw"
assert data["modules"]["engines/pageimport.py"] == "draw"
assert len(data["modules"]) == 199
```

并更新相邻注释，说明 `ca5cf37` 新增四个 offline drawing 模块、期望为 199 行。
没有使用 `>=`，没有删减任何原有逐模块断言，没有改无关测试凑绿。

## 兼容矩阵

| 面 | 改动 | 验证 |
|---|---|---|
| CLI / 运行时 / API | 无变化（`src/**` 未改） | 不涉及行为路径；仅测试与报告变更 |
| owner 清单 `contracts/module-owners.json` | 无变化（199 个真实模块，SHA-256 `183F3E12…E5018A`） | 诊断脚本 `manifest_count=disk_count=199`、双向差集为空 |
| owner 规则/跨层守卫 | 无变化 | `test_owner_rules.py` 16 个测试在 42 passed 的 focused 中通过 |
| 三个命令锚点测试 | 计数 195→199，补 4 个显式 owner 断言 | 四文件 focused 全绿（见下） |
| 其它 manifest 消费者 | 无变化 | 8 个文件 224 passed；`test_doc_claims` 相关节点 1 passed |

## Negative controls（变异验证）

所有备份与日志均留在 gitignored `.tmp_base_owner_1222/`，未进入 git。

### M1：删掉清单里的真实模块（`engines/directlabels.py`）

- 备份：`Copy-Item contracts\module-owners.json .tmp_base_owner_1222\M1-contracts-module-owners.json.bak -Force`
- 原文件 SHA-256：`183F3E120508E6D4BF898904AF1CCFD08A12BDD647F8731AB360AF85BFE5018A`
- 变异：从 `modules` 中精确删掉 `    "engines/directlabels.py": "draw",` 一行（Python 校验该行全局恰好 1 次；JSON 仍合法，模块数变 198）
- 命令：

```text
E:\boardwise\.venv\Scripts\python.exe tools\swarm_task.py run-tests --repo E:\boardwise\.tmp_wt\base-owner-1222 --mode focused --timeout-seconds 600 tests/test_540_cli_draw.py::test_owner_manifest_covers_the_two_command_modules tests/test_owner_rules.py::test_every_module_has_exactly_one_owner
```

- 读数：`2 failed in 0.31s`；`L1 focused failed  0.88s  E:\boardwise\.tmp_wt\base-owner-1222\.tmp_release_checks\v0.6.8\focused-61390450af\result.json`；`LASTEXITCODE=1`
- 红节点：
  - `tests/test_540_cli_draw.py::test_owner_manifest_covers_the_two_command_modules`：`KeyError: 'engines/directlabels.py'`（`tests\test_540_cli_draw.py:121`）
  - `tests/test_owner_rules.py::test_every_module_has_exactly_one_owner`：`modules with no owner in the manifest: ['engines/directlabels.py']`（`tests\test_owner_rules.py:303`）
- 还原：`Copy-Item .tmp_base_owner_1222\M1-contracts-module-owners.json.bak contracts\module-owners.json -Force`；还原后 SHA-256 `183F3E120508E6D4BF898904AF1CCFD08A12BDD647F8731AB360AF85BFE5018A`，与变异前一致；`git diff --exit-code -- contracts/module-owners.json` 退出码 0，无残留。

### M2：把测试里的新模块 owner 断言打成错误 owner

- 备份：`Copy-Item tests\test_540_cli_review.py .tmp_base_owner_1222\M2-test_540_cli_review.py.bak -Force`
- 原文件 SHA-256：`BC389B61785D15AEBA72091C30C2979B016CC52A1A5ABC21D375B4850CE89C6E`
- 变异：在 `test_owner_manifest_covers_review_commands` 中把
  `assert data["modules"]["engines/directlabels.py"] == "draw"` 改为 `== "review"`
  （变异后位置 `tests/test_540_cli_review.py:115`）
- 命令：

```text
E:\boardwise\.venv\Scripts\python.exe tools\swarm_task.py run-tests --repo E:\boardwise\.tmp_wt\base-owner-1222 --mode focused --timeout-seconds 600 tests/test_540_cli_review.py::test_owner_manifest_covers_review_commands
```

- 读数：`1 failed in 0.30s`；`L1 focused failed  0.89s  E:\boardwise\.tmp_wt\base-owner-1222\.tmp_release_checks\v0.6.8\focused-bc59217503\result.json`；`LASTEXITCODE=1`
- 红节点：`tests/test_540_cli_review.py::test_owner_manifest_covers_review_commands`，`AssertionError: assert 'draw' == 'review'`（`tests\test_540_cli_review.py:115`）
- 还原：`Copy-Item .tmp_base_owner_1222\M2-test_540_cli_review.py.bak tests\test_540_cli_review.py -Force`；还原后 SHA-256 仍为 `BC389B61785D15AEBA72091C30C2979B016CC52A1A5ABC21D375B4850CE89C6E`；断言恢复为 `== "draw"`，`git diff` 只保留本批 8 行预期改动，无变异残留。

## 测试记录（均只走 `tools/swarm_task.py run-tests`）

### 必跑：修复后 4 文件 focused（最终运行）

```text
E:\boardwise\.venv\Scripts\python.exe tools\swarm_task.py run-tests --repo E:\boardwise\.tmp_wt\base-owner-1222 --mode focused --timeout-seconds 600 tests/test_540_cli_draw.py tests/test_540_cli_review.py tests/test_540_cli_shared.py tests/test_owner_rules.py
```

- 汇总原文：`42 passed in 10.13s`
- wrapper 原文：`L1 focused passed  10.73s  E:\boardwise\.tmp_wt\base-owner-1222\.tmp_release_checks\v0.6.8\focused-555d0f6e4b\result.json`
- `LASTEXITCODE=0`；result JSON：`status=passed`、`pytest.passed=42`、`pytest.failed=[]`、`pytest.skipped=0`，
  targets 为上述四个文件。
- 变异前同一修复状态还跑过一次：`42 passed in 17.43s`、`L1 focused passed  18.64s`、
  `focused-3b2390188a`、`LASTEXITCODE=0`。

### 其它 manifest 消费者（点名文件）

```text
E:\boardwise\.venv\Scripts\python.exe tools\swarm_task.py run-tests --repo E:\boardwise\.tmp_wt\base-owner-1222 --mode focused --timeout-seconds 600 tests/test_038y2_pad_overlap.py tests/test_038y5_pcb_gate.py tests/test_540_shared_connectivity.py tests/test_540_shared_decap.py tests/test_540_shared_naming.py tests/test_541_run_manifest.py tests/test_doc_wave1_arch_cleanup.py tests/test_review_assets.py
```

- 汇总原文：`224 passed in 4.31s`
- wrapper：`L1 focused passed  4.97s  E:\boardwise\.tmp_wt\base-owner-1222\.tmp_release_checks\v0.6.8\focused-ce6add4df6\result.json`
- `LASTEXITCODE=0`；result JSON targets 为上述 8 个文件，passed=224、failed=0。

另跑 `tests/test_doc_claims.py` 中引用 manifest 的节点：

```text
E:\boardwise\.venv\Scripts\python.exe tools\swarm_task.py run-tests --repo E:\boardwise\.tmp_wt\base-owner-1222 --mode focused --timeout-seconds 600 tests/test_doc_claims.py::test_the_lceda_cli_adapter_is_closed_and_documented_as_the_primary_channel
```

- `1 passed in 0.48s`；`L1 focused passed  1.07s`；`LASTEXITCODE=0`。
- 该文件属于其它并行任务域，本批未修改它（仅运行一个只读节点）。

### 基线 / 范围声明

- 基线复现由主代理诊断日志 `.tmp_baseline_diag_1222/focused.log` 提供：3 个目标节点均为
  `assert 199 == 195`；本批未重复运行修复前的基线（派单标注为可选项）。
- 本批未发现其它与 owner 无关的失败节点；上述所有 focused 运行 0 failed。
- 未运行 L2（release）或 L3（full）；未 push、未 merge 到 `main`、未操作其它 worktree。
- 最终 `git status --porcelain` 在提交后为空；scratch 全在 gitignored `.tmp_base_owner_1222/`。
