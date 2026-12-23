# sh-bom-props-1223 变异验证记录

全程在任务 worktree `E:\boardwise\.tmp_wt\sh-bom-props-1223` 内操作；未用 `git checkout` / `git restore`，恢复只靠 `Copy-Item`。

## 备份与 SHA-256

- 开工前原始备份：`.tmp_mut/schematic.py.bak`，`D11C79F6E0455183AD37AA2948145C53B310FBAC1721FEBC55A568802A2D4CA0`（改动前基线）。
- 变异前最终版备份：`.tmp_mut/schematic.py.mutation-bak`，`CDB792AEFBEC3A25F37AEBDE8264DC420892662013A9C6627C60490D8B3CDF18`。
- 每次变异前、恢复后均核对 `Get-FileHash -Algorithm SHA256`；M1/M2 恢复后源文件哈希均为 `CDB792AEFBEC3A25F37AEBDE8264DC420892662013A9C6627C60490D8B3CDF18`，与备份一致。

## M1：实例读取条件改为 `if False:`

变异位置：`src/boardwise/parsers/schematic.py` 的实例分支
`if "Add into BOM" in inst.attrs:` → `if False:`（库兜底分支保留）。

受控命令：
`E:\boardwise\.venv\Scripts\python.exe tools/swarm_task.py run-tests --mode focused tests/test_sh1223_add_into_bom.py`

红时汇总行：
`5 failed, 4 passed in 0.60s`
（失败：`test_instance_value_is_verbatim_and_overrides_the_library`、`test_verbatim_values_do_not_alter_convert_to_pcb`、`test_component_props_serialization_reads_the_verbatim_key`、`test_two_public_read_only_fixtures_carry_verbatim_bom_values`、`test_duplicate_designator_findings_do_not_change_with_the_new_key`）

恢复：`Copy-Item .tmp_mut/schematic.py.mutation-bak src/boardwise/parsers/schematic.py -Force`；恢复后哈希与上节备份一致。复跑同一受控命令：
`9 passed in 0.53s`

## M2：库兜底分支改为不执行

变异位置：`src/boardwise/parsers/schematic.py` 的库兜底分支
`elif LIBRARY_BOM_KEY in meta:` → `elif False:`（实例分支保留）。

同一受控命令红时汇总行：
`2 failed, 7 passed in 0.42s`
（失败：`test_library_value_falls_back_only_when_the_instance_omits_it`、`test_two_public_read_only_fixtures_carry_verbatim_bom_values`）

恢复：同一 `Copy-Item -Force`；恢复后哈希仍为 `CDB792AEFBEC3A25F37AEBDE8264DC420892662013A9C6627C60490D8B3CDF18`。复跑同一受控命令：
`9 passed in 0.55s`

## 结论

M1 与 M2 均使新测试 `failed>0`，证明实例优先与库兜底两条 causally 分支都被覆盖；两次 `Copy-Item` 恢复后 SHA-256 全部相等并转绿。未触碰白名单外文件或规则层。
