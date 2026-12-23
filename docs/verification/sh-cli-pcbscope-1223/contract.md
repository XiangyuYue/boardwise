# sh-cli-pcbscope-1223 合同与验收

本批只改 `src/boardwise/cli.py`；新测试 `tests/test_sh1223_cli_pcbscope.py`；证据两篇在本目录。
基线 `258f0693f73e109cbdc3111ba55c4bf850a1c2e5`（已含 rev-crossboard-pcb）。
基线 `src/boardwise/cli.py` SHA-256 `8dfd558c247ae357ef20d886bebcb5b339730c4e13446e1f2424b9020beba989`；
改后（变异备份同值）SHA-256 `806836d4b37511a5c59a544ab8c9bf9a49cb3b983602f0a228c783fd2db37711`。

## A. partial checkpoint / resume 键对齐

引擎 `pcb_resume_keys(units)` 是唯一键源：同一 BOARD uuid 有 ≥2 份 PCB 时按顺序给 `::pcb:0/1`，
普通单 PCB / 独立多 BOARD 仍是旧的两参 `pcb_resume_key` 字符串。CLI 现在在 **units 列表层面一次**
算键表，再按索引与 unit 配对：

1. `_cmd_checkup` 的 resume 块（`if resume_partial is not None`）：
   `pcb_order_units = pcb_units if pcb_units is not None else review_units(path)`，然后
   `pcb_order_keys = pcb_resume_keys(pcb_order_units)`。这正是 `_run_pcb_runner` 实际传给
   `run_pcb_review(units=units)` 的列表（默认 `pcb_units is None`，引擎自己调 `review_units`；
   `--board` 时 `pcb_units` 是过滤后的子集），逐项相等。
2. `order` 的 PCB 部分用 `pcb_order_keys`；`done` 的 PCB 单元不存键，改为按位置取同一张键表的
   前缀键；`remaining_pcb_keys`、`pcb_run_titles` 用 `zip(pcb_order_units, pcb_order_keys)`；
   `resume_pcb_entries` 用 partial 中已完成的 PCB 单元（前缀）与同一键表 `zip` 后写入，键与
   引擎 `unit_keys[index]` 完全一致。
3. `_checkup_resume` 的重复身份校验：PCB 单元的 identity 改为 partial 内 PCB 单元经
   `pcb_resume_keys` 消歧后的键（两张同 uuid 的 PCB 不再被误判为重复身份而拒）；原理图单元
   仍用裸 uuid/title。
4. `_checkup_resume_pcb_rows`：对 `section["boards"]` 的 `(title, boardUuid)` 列表整体算
   `pcb_resume_keys` 得 entry_keys，partial 的 PCB 单元是本次 unit 顺序的前缀，与 entry_keys
   `zip` 得 checkpoint 映射；每条 entry 按自己的 key 认领行，不再用裸 uuid。
5. 旧歧义板裸 uuid checkpoint：`done` 的 `::pcb:0` 与 `order` 前缀不等（或 runner 不认裸键），
   被 `resume-partial-not-prefix` / 不匹配拒绝，**不会**被套到两份 PCB 上；引擎仍把裸键放
   `known_keys` 不报 unmatched。

普通单 PCB / 独立多 BOARD 下 `pcb_resume_keys` 与旧两参键逐字节相同，partial 格式未加字段，
普通 resume 输出与基线一致（`test_large_project_resume.py` 18 passed 原样绿）。

## B. completion 识别「封装对账未做」

新增 `_pcb_footprint_unchecked(pcb_review)`：任一 `pcb_review.boards[]` 的
`footprintScope.checked is False` 或 `status == "ambiguous-partition"` 即为真。

- `_completion_body(..., pcb_footprint_unchecked=False)`：为真时 `verdict = "incomplete"`，
  `verdictWhy` 末尾追加「同一 board 关联多份 PCB 且缺器件分区映射，封装对账未做（非检查通过）」；
  仅此时返回 additive 的 `completion["pcbFootprintUnchecked"] = True`。
- **不新增 `coverage` 键**：`coverage` 精确键集合/值与基线不变，`test_185_conclusion.py`
  原样 18 passed。
- `_completion_section(..., pcb_review=None)`（`_cmd_checkup` 传入同一 `pcb_review`）；
  `_completion_from_report` 从 `report["pcb_review"]` 重算，因此 `need-datasheet` /
  `triage` / `review finalize` 的 re-gate 不会丢门。
- `_completion_coverage_gates` 读 `completion["pcbFootprintUnchecked"]` 给出
  `pcb_footprint_unchecked`，`_review_conclusion` 追加同一句，维持「conclusion 说无 ERROR
  ⇔ verdict complete」；`summary.exitCode` 经 `_exit_code_with_verdict` 升为 3。
- `mayQuotePassed` 由引擎 `conclusion_section` 按 `verdict == "complete"` 派生，故为 False。
- 新测试还验证：歧义板报告（`incomplete` + 已披露 oneLiner）经 `review finalize` 正常返回 0。

## 兼容矩阵

| 场景 | resume 键 | verdict / mayQuotePassed | coverage |
|---|---|---|---|
| 单 PCB | 与基线逐字节相同 | 不变 | 不变 |
| 独立多 BOARD 各一 PCB | 裸 uuid | 不变 | 不变 |
| 同 BOARD 多 PCB 无映射 | `uuid::pcb:0/1` | incomplete / False | 键集合不变 |
| 显式 `--board` 且歧义 | `_explicit_pcb_units` 仍 exit 2 `ambiguous-pcb-link`（未改） | — | — |
| 在线未覆盖声明 | 不受影响 | 仍为披露非门 | 不变 |
| `--resume`（普通/歧义） | 与 runner `pcb_resume_keys` 逐项一致 | 与不中断运行一致 | 不变 |

Negative control：单 PCB/正常独立板的 verdict、oneLiner、coverage 键集合、`mayQuotePassed` 由
`test_185_conclusion.py`（18 passed）、`test_126d_pcb_verdict_gate.py`（18 passed）、
`test_540_cli_review.py`、`test_checkup_cli.py`、`test_025d_checkup_report.py` 原样绿证明；
显式 `--board` 的 `ambiguous-pcb-link` exit 2 由 `test_large_project_resume.py` /
`test_540_cli_review.py` 等既有用例覆盖，未改该分支。

回退：仅回退本批 `src/boardwise/cli.py` 与 `tests/test_sh1223_cli_pcbscope.py`（及证据目录）；
无 schema 变更、无新增 `coverage` 键、无数据迁移。

## 实测读数（run-tests，单文件 focused）

改动前新测试：`3 failed, 1 passed in 6.01s`；`L1 focused failed 7.54s`。
改动后：
- `tests/test_sh1223_cli_pcbscope.py`：`5 passed in 0.60s`，`L1 focused passed 1.31s`
- `tests/test_sh1223_cli_dryrun_hunt.py`：`8 passed in 0.87s`
- `tests/test_540_cli_review.py`：`7 passed in 4.23s`
- `tests/test_checkup_cli.py`：`59 passed in 12.02s`
- `tests/test_025d_checkup_report.py`：`16 passed in 1.33s`
- `tests/test_126d_pcb_verdict_gate.py`：`18 passed in 23.55s`
- `tests/test_rev1223_pcb_scope.py`：`6 passed in 0.16s`
- `tests/test_large_project_resume.py`：`18 passed in 2.10s`
- `tests/test_537d_finalize_cli.py`：`77 passed in 3.09s`
- `tests/test_537d_finalize_validation.py`：`108 passed in 0.41s`
- `tests/test_dsh_plugin_sync.py`：`7 passed in 5.64s`
- `tests/test_185_conclusion.py`：`18 passed in 141.44s (0:02:21)`，`L1 focused passed 142.32s`

（每个文件均单独调用 `tools/swarm_task.py run-tests --mode focused --timeout-seconds 400 <file>`。）
