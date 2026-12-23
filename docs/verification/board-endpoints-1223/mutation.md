# board-endpoints-1223 变异验证

对象：`src/boardwise/core/board_endpoints.py`，基线 SHA-256
`F6EB305F3B879380BFBB483DFDEE4727C3F885FD533D175AE7F9433699AB6D72`。
原始备份在工作树内 `.tmp_mut/`（gitignored），未修改既有夹具或生产代码。

## M1：`requiresExternalCircuitEvidence` 恒 False

变异：把 `summarize_board_endpoints` 中
`len(group) > 0 and not has_component_pins` 替换为 `False`。

* 原始/备份 SHA-256：`F6EB305F3B879380BFBB483DFDEE4727C3F885FD533D175AE7F9433699AB6D72`
* 变异后 SHA-256：`392FDF1118D868AE82FB83D0A5C0CDC43DAFE2AB905BD92F874E1F83B807AA81`
* 命令：`E:\boardwise\.venv\Scripts\python.exe tools/swarm_task.py run-tests --mode focused tests/test_board_endpoints_1223.py`
* 红读数（exit 1）：`2 failed, 5 passed in 1.91s`；失败项：
  * `test_summary_judgement_counts_coverage_and_order_invariance`
  * `test_geometry_and_live_consumers_are_equivalent_on_shared_facts`
  * `L1 focused failed 2.72s`
* 用 `Copy-Item -Force` 从备份恢复后 SHA-256：`F6EB305F3B879380BFBB483DFDEE4727C3F885FD533D175AE7F9433699AB6D72`
* 恢复哈希相等：`True`
* 复跑绿读数（exit 0）：`7 passed in 1.72s`；`L1 focused passed 2.41s`

全日志留在 `.tmp_mut/M1.red.log` 与 `.tmp_mut/M1.green.log`。

## M2：把未读铜层 `None` 归一为无铜层 `()`

变异：把 `_layer_tuple` 的 `if value is None: return None` 改为 `return ()`，
模拟丢失「未读」语义。

* 原始/备份 SHA-256：`F6EB305F3B879380BFBB483DFDEE4727C3F885FD533D175AE7F9433699AB6D72`
* 变异后 SHA-256：`9A880484D331C3272522955599DDF6DBE3606EE77B4978B479068BFCFF10C05E`
* 命令同上。
* 红读数（exit 1）：`2 failed, 5 passed in 1.84s`；失败项：
  * `test_geometry_classification_priority_and_metadata`
  * `test_geometry_and_live_consumers_are_equivalent_on_shared_facts`
  * `L1 focused failed 2.58s`
* 用 `Copy-Item -Force` 恢复后 SHA-256：`F6EB305F3B879380BFBB483DFDEE4727C3F885FD533D175AE7F9433699AB6D72`
* 恢复哈希相等：`True`
* 复跑绿读数（exit 0）：`7 passed in 1.70s`；`L1 focused passed 2.46s`

全日志留在 `.tmp_mut/M2.red.log` 与 `.tmp_mut/M2.green.log`。

两项变异均在不改测试的前提下令目标断言转红，并只靠备份恢复后转绿；未使用
`git checkout/restore`。当前源文件 SHA-256 已回到原始
`F6EB305F3B879380BFBB483DFDEE4727C3F885FD533D175AE7F9433699AB6D72`。
