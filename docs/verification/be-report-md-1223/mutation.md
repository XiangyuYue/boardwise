# be-report-md-1223 变异验证（真跑）

测试入口均为 worktree 内
`E:\boardwise\.venv\Scripts\python.exe tools/swarm_task.py run-tests --mode focused <单文件>`
（当前 CLI 从当前目录 `.boardwise-task.json` 读任务，`run-tests` 没有 `--task-id` 参数）。
备份/恢复均用 Python `shutil.copy2`，并读文件字节的 SHA-256；未使用任何 git 恢复命令。

改动后、变异前的基线备份（`.tmp_be_md_1223/` 为 gitignored 临时目录）：

- `src/boardwise/engines/pcbreview.py`
  - 改动前 `3962451c79e303dd0752ddc579adecc8ab2d915ac5ca36b67cb8ba538e335b8c`
  - 改动后 / 变异备份 `a35a8cbd0544f6e42d935bf9c3e02364703907152c7cc8bfc3ef416ee382cc6c`
- `src/boardwise/engines/checkup.py`
  - 改动前 `9d3cd6cd5f67383c986eb9f227131f5bb17bfa4c6b7c82f4f1c77837ab858886`
  - 改动后 / 变异备份 `5a1e61049fbb1865006458682f33ea0be36095b6d74f38ec1fb34814735eaf8a`

## M1：`pcbreview.py` resume 分支去掉展示键补算

- 备份：`shutil.copy2(pcbreview.py, ".tmp_be_md_1223/pcbreview.py.postchange.bak")`；
  备份与源 SHA-256 同为
  `a35a8cbd0544f6e42d935bf9c3e02364703907152c7cc8bfc3ef416ee382cc6c`。
- 变异：删除 resume 分支里的
  `resumed_entry["boardEndpoints"] = _offline_board_endpoints_summary(board)`，只保留
  `boards.append(resumed_entry)`（旧 checkpoint 的陈旧 `boardEndpoints` 不再被覆盖）。
- 实测红（`run-tests --mode focused tests/test_be_report_md_1223.py`）：

```
>       assert resumed_entry["boardEndpoints"] == live
E       AssertionError: assert {'version': 1...Net': [], ...} == {'version': 1...e, ...}], ...}
E         {'byNet': []} != {'byNet': [{'net': 'MECH_ONLY', ...}, {'net': 'VCC', ...}]}
E         {'totalEndpoints': 0} != {'totalEndpoints': 2}
FAILED tests/test_be_report_md_1223.py::test_run_pcb_review_resume_recomputes_endpoints_without_mutating_checkpoint
1 failed, 2 passed in 0.22s
L1 focused failed  0.93s  E:\boardwise\.tmp_wt\be-report-md-1223\.tmp_release_checks\v0.6.9-rc.1\focused-ffae74645f\result.json
```

- 恢复：`shutil.copy2(".tmp_be_md_1223/pcbreview.py.postchange.bak", pcbreview.py)`；
  恢复后源 SHA-256 = `a35a8cbd0544f6e42d935bf9c3e02364703907152c7cc8bfc3ef416ee382cc6c`，
  与备份一致（断言 `equal True`）。
- 恢复后复跑绿：`3 passed in 0.16s`；
  `L1 focused passed  0.87s ... focused-fd62a35bad/result.json`。

## M2：`checkup.py` 新小节对 `totalEndpoints == 0` 也输出

- 备份：`shutil.copy2(checkup.py, ".tmp_be_md_1223/checkup.py.postchange.bak")`；
  备份与源 SHA-256 同为
  `5a1e61049fbb1865006458682f33ea0be36095b6d74f38ec1fb34814735eaf8a`。
- 变异：把 `_render_board_endpoints_section` 里的
  `if total <= 0 and not requires: continue` 临时改成 `if False: continue`，
  让零端点板也进入小节输出。
- 实测红（同一 focused 命令）：

```
>       assert missing_markdown == zero_markdown == none_markdown
E       AssertionError: assert '# boardwise ...le：(无，在线路径)\n' == '# boardwise ...le：(无，在线路径)\n'
E         Skipping 2057 identical leading characters in diff, use -v to show
E         - ### 板外端点与安装焊盘披露（附加视图）
E         - #### 板：PCB1（boardUuid：`board-1`）...
FAILED tests/test_be_report_md_1223.py::test_markdown_shows_endpoint_disclosure_without_changing_front_page
FAILED tests/test_be_report_md_1223.py::test_zero_endpoint_reports_render_byte_for_byte_identically
2 failed, 1 passed in 0.22s
L1 focused failed  1.09s  E:\boardwise\.tmp_wt\be-report-md-1223\.tmp_release_checks\v0.6.9-rc.1\focused-99c630ba06\result.json
```

- 恢复：`shutil.copy2(".tmp_be_md_1223/checkup.py.postchange.bak", checkup.py)`；
  恢复后源 SHA-256 = `5a1e61049fbb1865006458682f33ea0be36095b6d74f38ec1fb34814735eaf8a`，
  与备份一致（断言 `equal True`）。
- 恢复后复跑绿：`3 passed in 0.15s`；
  `L1 focused passed  1.03s ... focused-a873f9884d/result.json`。

## 结论

两处因果 hunk 均有对应测试在变异下先红、恢复后转绿；恢复后的文件哈希与各自
改动后备份哈希逐字一致。备份保留在 gitignored 的 `.tmp_be_md_1223/`，不进入提交。
