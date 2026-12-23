# rev-crossboard-pcb-1223 — 变异验证（M1 / M2）

全部命令 workdir=`E:\boardwise\.tmp_wt\rev-crossboard-pcb-1223`，Python=`E:\boardwise\.venv\Scripts\python.exe`，
测试只走 `tools/swarm_task.py run-tests --mode focused tests/test_rev1223_pcb_scope.py`。未用 git 恢复/删除。

## 备份与 SHA-256

`Copy-Item <生产文件> .tmp_mut\<name>.fixed.bak -Force`（修复后快照，恢复源）：

- `pcbreview.fixed.bak` = `6A5DD4EBF01E0CE3A72EA69BCE18100E830ABFFD32B5DD745E09C021B5EB2D23`
- `footprint.fixed.bak` = `39237AE4F9C770C5E02B6CC69BC5AED7A1044AB895E264F6A5DBDBCA5F21E872`

说明：首次备份 `.tmp_mut\*.bak` 是**改动前基线**，第一次恢复误回了基线（读到 4/6 failed）；已保留为基线快照，
随后用修复后快照 `.fixed.bak` 重做全部变异与恢复，以下为最终有效读数。

## M1 — 多 PCB 缺失守卫改 `if False:`

替换锚点（`src/boardwise/rules/pcb/footprint.py`）：
`if _ambiguous_partition_without_mapping(explicit_scope, scope_note):`
→ `if False:  # M1 mutation`

- 变异后 SHA-256：`DC04E6C127E3BCA69E7F759B866018F5ABE9088866DC2F72922FC07205F440B9`
- `run-tests --mode focused tests/test_rev1223_pcb_scope.py` 汇总行原文：
  - `FAILED tests/test_rev1223_pcb_scope.py::test_same_board_two_pcbs_do_not_invent_missing_parts`
  - `FAILED tests/test_rev1223_pcb_scope.py::test_ambiguous_pcbs_with_the_same_title_still_do_not_blame_each_other`
  - `2 failed, 4 passed in 0.21s`
  - `L1 focused failed  0.86s`
- `Copy-Item .tmp_mut\footprint.fixed.bak src\boardwise\rules\pcb\footprint.py -Force`
- 恢复后 SHA-256：`39237AE4F9C770C5E02B6CC69BC5AED7A1044AB895E264F6A5DBDBCA5F21E872`（= 备份）
- 恢复后三文件复跑：`44 passed in 16.47s`、`L1 focused passed  17.15s`。

## M2 — resume key 消歧后缀去掉

替换锚点（`src/boardwise/engines/pcbreview.py` `pcb_resume_keys` 内）：
`        disambiguator = str(ordinal)`
→ `        disambiguator = None  # M2 mutation`

- 变异后 SHA-256：`47C2F4C76B2F7AFDC04BB8A3FE64A46FF9D8642A209B04B69B2858ECFE4BAE6F`
- `run-tests --mode focused tests/test_rev1223_pcb_scope.py` 汇总行原文：
  - `FAILED tests/test_rev1223_pcb_scope.py::test_pcb_resume_keys_are_unique_for_duplicate_board_links_and_stable`
  - `FAILED tests/test_rev1223_pcb_scope.py::test_ambiguous_pcbs_never_share_a_legacy_checkpoint`
  - `2 failed, 4 passed in 0.31s`
  - `L1 focused failed  1.24s`
- `Copy-Item .tmp_mut\pcbreview.fixed.bak src\boardwise\engines\pcbreview.py -Force`
- 恢复后 SHA-256：`6A5DD4EBF01E0CE3A72EA69BCE18100E830ABFFD32B5DD745E09C021B5EB2D23`（= 备份）
- 恢复后三文件复跑：`44 passed in 15.71s`、`L1 focused passed  16.85s`。

## 结论

M1 让「同 board 两份 PCB 各 0 ERROR / 同 title 不互诬」红；M2 让「两份 PCB resume key 不同」及
「legacy checkpoint 不串」红；恢复后均绿且生产文件 SHA-256 与修复后备份逐字一致。
