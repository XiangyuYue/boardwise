# 1223 变异验证记录

## SHA-256（`src/boardwise/engines/pcbreview.py`）

| 状态 | SHA-256 |
| --- | --- |
| 基线（`HEAD` = 97c4cf8 的 git blob） | `268F447D9F2C9740AA5A4BD7E1EF1CABDF991D7756A0EDA34000E684784E8448` |
| 改后（本批实现） | `3962451C79E303DD0752DDC579ADECC8AB2D915AC5CA36B67CB8BA538E335B8C` |
| M1（`board_endpoints=None`） | `2687D394C29CE9D7B72DE045C2A601954030E0158C1E3BDDACBE7DD328B0D85D` |
| M2（`named_designators=None`） | `6DB9AAC0FA221E4B079D52C1655F65340E21333641CA162206ED025A10EE4AA3` |
| M3（`component_nets` 为空） | `4CDB4C7F53697578DEFC1346EC621D9C5DF86C2913466A5925C54FD5398DDDAD` |
| 恢复后 | `3962451C79E303DD0752DDC579ADECC8AB2D915AC5CA36B67CB8BA538E335B8C`（与改后相等） |

流程：`Copy-Item` 备份改后 `pcbreview.py` 到 `.tmp_bereport/pcbreview.py.orig`；对当前文件
做单处文本替换 → 跑新测试 → `Copy-Item` 备份恢复 → `Get-FileHash` 与改后 SHA-256 比对。
未使用 `git checkout --` / `git restore`。三次均 `RESTORED_EQ True`。

## 命令原文与结果

固定命令：

`E:\boardwise\.venv\Scripts\python.exe tools/swarm_task.py run-tests --mode focused tests/test_board_endpoints_report_1223.py`

改后绿（恢复后复跑）：

`5 passed in 0.37s`

`L1 focused passed  1.12s  ...\.tmp_release_checks\v0.6.9-rc.1\focused-6f53df863a\result.json`

M1：把传给 `_board_entry` 的 `board_endpoints=board_endpoints,` 改为 `board_endpoints=None,`。

`5 failed in 0.56s`（5 个用例全红：shape、pure disclosure、order、named ids、public fixture）

`L1 focused failed  1.61s  ...\focused-7d57d42908\result.json`

M2：把 `named_designators=named_designators,` 改为 `named_designators=None,`。

`assert 3 == 4`，`1 failed, 4 passed in 0.42s`（孤立位号焊盘被跳过导致总数从 4 变 3）

`L1 focused failed  1.24s  ...\focused-bf00f1371e\result.json`

M3：让 `component_nets` 推导恒空（`if False and getattr(pad, "component", None)`）。

`2 failed, 3 passed in 0.39s`（synthetic 的 VCC 行与公开夹具的 `+5V` 行把
`hasComponentPins` 误报为 False、`requiresExternalCircuitEvidence` 误报为 True）

`L1 focused failed  1.07s  ...\focused-6e01828f1e\result.json`

每次恢复后均 `RESTORED_EQ True 3962451C79E303DD0752DDC579ADECC8AB2D915AC5CA36B67CB8BA538E335B8C`，
并复跑新测试为绿（见上）。原始日志留在被 gitignore 的 `.tmp_bereport/mut_M*.log`。

## 关联回归（逐文件 focused）

- `tests/test_board_endpoints_report_1223.py`：`5 passed in 0.37s`
- `tests/test_rev1223_pcb_scope.py`：`6 passed in 0.15s`
- `tests/test_105_b4b_designator_membership.py`：`33 passed in 23.04s`
- `tests/test_169_pcb_rules_errored.py`：`5 passed in 10.71s`
- `tests/test_038p_eprj3_multi_pcb.py`：`10 passed in 0.45s`
- `tests/test_189a2_schematic_nets.py`：`18 passed in 0.82s`
- `tests/test_151_footprint_consistency.py`：`26 passed in 12.04s`
- `tests/test_126a_pcb_review_plumbing.py`：`1 failed, 14 passed in 27.21s`；
  唯一失败为 `test_the_rulebody_digest_covers_the_pcb_subpackage`
  （`assert '8999186d' == '13b01bc6'`）。该 digest 只覆盖 `rules/pcb` 子包，本批 diff 仅
  `src/boardwise/engines/pcbreview.py`、新测试与验证文档，未改 `rules/pcb`，按既有
  不相关红项披露，未在本批调参或改断言。
