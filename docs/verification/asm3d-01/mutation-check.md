# asm3d-01 因果变异验证记录（先红后恢复，cp 备份 + SHA-256 核对）

## 最终干净源码受控测试基线

- 命令：`E:/boardwise/.venv/Scripts/python.exe E:/boardwise/tools/swarm_task.py run-tests --repo E:/boardwise/.tmp_wt/asm3d-01 --mode focused tests/test_assembly3d_core.py tests/test_assembly3d_cli.py`
- 返回码：`0`

```
[focused-e33606dc5d] pytest  E:\boardwise\.venv\Scripts\python.exe -m pytest -p tools.release_check -q -n 0 --rootdir=E:\boardwise\.tmp_wt\asm3d-01 --confcutdir=E:\boardwise\.tmp_wt\asm3d-01 --basetemp=.tmp_pt_release_ca29e6a95d13 tests/test_assembly3d_core.py
9 passed in 2.47s
L1 focused passed  3.07s  E:\boardwise\.tmp_wt\asm3d-01\.tmp_release_checks\v0.6.9-rc.4\focused-e33606dc5d\result.json
```

（注：release_check.py 的步骤摘要行只打印第一个 target 文件名作标题，pytest 实际收集两个文件共 9 项用例：core 7 项 + CLI 2 项；本次干净跑 9 passed。）

## M1_dz_ignore_z_bot_b

- 被变异文件：`src/boardwise/assembly3d/assemble.py`
- 原始 SHA-256：`fb54f11efa8be40984e5610e28ec86e0517c4cab683b90e83cf5bc7ccac027a2`
- 备份 SHA-256：`fb54f11efa8be40984e5610e28ec86e0517c4cab683b90e83cf5bc7ccac027a2`
- 变异后 SHA-256：`d703db53696a8d921753c54e4a254f86a67ed0299cab041f5db277bb8f043c29`（与原始不同：true）
- 恢复后 SHA-256：`fb54f11efa8be40984e5610e28ec86e0517c4cab683b90e83cf5bc7ccac027a2`（与原始完全一致：true）
- 变异下受控测试退出码：`1`（非 0，证明指定断言先红，非空转测试）

```
[focused-c18a3ce207] pytest  E:\boardwise\.venv\Scripts\python.exe -m pytest -p tools.release_check -q -n 0 --rootdir=E:\boardwise\.tmp_wt\asm3d-01 --confcutdir=E:\boardwise\.tmp_wt\asm3d-01 --basetemp=.tmp_pt_release_b359deb97e02 tests/test_assembly3d_core.py
FAILED tests/test_assembly3d_core.py::test_placement_gap_invariant_normal_and_flip
FAILED tests/test_assembly3d_core.py::test_analytic_box_truth_and_clear - ass...
FAILED tests/test_assembly3d_core.py::test_missing_top_cap_no_fake_overlap - ...
FAILED tests/test_assembly3d_core.py::test_pin_into_lower_pcb_substrate_and_exclusions
4 failed, 3 passed in 1.36s
L1 focused failed  1.94s  E:\boardwise\.tmp_wt\asm3d-01\.tmp_release_checks\v0.6.9-rc.4\focused-c18a3ce207\result.json
```

## M2_overlap_no_z_intersection_check

- 被变异文件：`src/boardwise/assembly3d/detect.py`
- 原始 SHA-256：`dc0aaba08da22e306a51718784e1b4eeac327cf48f549657a729aaf2c03565b0`
- 备份 SHA-256：`dc0aaba08da22e306a51718784e1b4eeac327cf48f549657a729aaf2c03565b0`
- 变异后 SHA-256：`14fc844916b6db5b048239faf6451d459774cb6efdfb2a692f2759c84752e1b3`（与原始不同：true）
- 恢复后 SHA-256：`dc0aaba08da22e306a51718784e1b4eeac327cf48f549657a729aaf2c03565b0`（与原始完全一致：true）
- 变异下受控测试退出码：`1`（非 0，证明指定断言先红，非空转测试）

```
[focused-cd6ad17966] pytest  E:\boardwise\.venv\Scripts\python.exe -m pytest -p tools.release_check -q -n 0 --rootdir=E:\boardwise\.tmp_wt\asm3d-01 --confcutdir=E:\boardwise\.tmp_wt\asm3d-01 --basetemp=.tmp_pt_release_bd491d476a12 tests/test_assembly3d_core.py
FAILED tests/test_assembly3d_core.py::test_analytic_box_truth_and_clear - Ass...
FAILED tests/test_assembly3d_core.py::test_missing_top_cap_no_fake_overlap - ...
2 failed, 5 passed in 1.35s
L1 focused failed  1.9s  E:\boardwise\.tmp_wt\asm3d-01\.tmp_release_checks\v0.6.9-rc.4\focused-cd6ad17966\result.json
```

## 纪律说明

- 变异备份通过文件复制完成、变异后用备份文件复制恢复并逐字节核对 SHA-256；未使用 `git checkout --` / `git restore` / `git reset`。
