# rail-flag-s22 — `_rail_flag_seat` 水平出脚沿轴引线最小修复验证报告

## 根因与最小改动
- `_rail_flag_seat` 在 native（`textPlacement="native-attr"`）下对水平出脚 `escape=(±1.0, 0.0)` 先按 `(0.0, hang)` 调 `_flag_anchor`，所得竖直引线 `lead` 非 None 时不检查首段方向直接 return，导致脚尖立即 90° 转折（S-22 拒因 `turned at the toe`），走不到下方已有的 `_flag_pin_lead`（069 sec.10 沿 `escape` 先直出再转折）。
- 改动仅限：新增紧邻 `_rail_flag_seat` 的私有辅助 `_lead_starts_along_escape(point, lead, escape)`，并将提前返回条件改为 `if lead is not None and _lead_starts_along_escape(point, lead, escape):`（原缩进块逐字不变）。
- `escape` 仅在 native 下非 None，非 native（`escape is None`）时辅助函数恒 True，旧 `symbol_rows`/默认字位路径字节级不变；native 下首段已沿 `escape` 的引线也仍走原分支。

## 测试与实测读数（全部经 `tools/swarm_task.py run-tests`）
- 基线 L0 `quick tests/test_p3_rail_stems.py`：`quick-2a3fb311c6` → `7 passed in 3.11s`。
- 修复后 L0 `quick tests/test_p3_rail_stems.py`：`quick-9e6f83dc0d` → `12 passed in 2.91s`（既有 7 + 纯追加 5）。
- L1 `focused` 批 1（`tests/test_p3_rail_stems.py tests/test_053b_drawcompiler.py tests/test_717h_legal_lateral_row.py tests/test_717c_mcu_flag_clearance.py`）：`focused-c4cca53d9a` → `116 passed, 2 skipped`（exit 0，`pytest.failed=[]`，steps[0].seconds=55.56）。
- L1 `focused` 批 2（`tests/test_first_draft_spec_enrichment.py tests/test_624a_layout_gates.py tests/test_098_ic_periphery.py tests/test_119_pose_ladder_widening.py tests/test_owner_rules.py`）：`focused-e87f502961` → `118 passed, 2 skipped in 77.75s`（exit 0，`pytest.failed=[]`）。
- 追加关联直调 `_rail_flag_seat` 的 L1 文件（`tests/test_p3_flag_lead_occupancy.py tests/test_548d_flag_orientation.py`）：`focused-9dce5fd6fb` → `30 passed in 0.94s`。
- 既有测试零删改：`tests/test_p3_rail_stems.py` `git diff --numstat` 为 `165 0`（165 行纯追加、0 删除）。

## 新增测试函数（5 个，纯追加于 `tests/test_p3_rail_stems.py`）
- `test_horizontal_ground_pin_lead_starts_along_escape_right`：朝右 GND 脚，直调 `_rail_flag_seat` 断言 `lead` 非 None、首段叉积 0/点积 >0 且 `_axis_stem_defects == []`。
- `test_horizontal_ground_pin_lead_starts_along_escape_left`：朝左 GND 脚，同上。
- `test_horizontal_power_pin_lead_starts_along_escape`：朝右电源轨旗（`hang=+1` 上挂），同上。
- `test_vertical_aligned_ground_pin_keeps_straight_lead`：containment，朝下 GND 脚 `escape==(0.0, hang)` 仍返回 2 点、长度 `FLAG_JOG` 的原直引线。
- `test_horizontal_gnd_pin_r2_rot0_passes_s20_and_s22_joint`：端到端 `dc.compile`（`native-attr`、无 `partTexts`、`userLocks` U1/R1/R2 rot 0、R0603 含非空 body/pins/texts），断言 `ok=True`、`_axis_stem_defects==[]`、`readability.check` `hard_violations==[]`、`min_text_gap>0` 及 R2 ref 左上 / value 左下。测试不读任何外部文件。

## 变异验证（单进程，`run-tests --mode quick tests/test_p3_rail_stems.py`）
- 定稿已提交源码 SHA-256：`AC1A9F78F03AF73C0E79993D9580F799F0A6E77E2C79252D8F624915CA3BFD08`（与变异验证通过的表达式完全相同，仅整理 docstring 与空行）。
- M1（把守卫条件强制 `True`，退回原行为）：`quick-a9473b2a23` → exit 1，`3 failed, 9 passed in 3.08s`。失败 nodeid：`test_horizontal_ground_pin_lead_starts_along_escape_right`（lead `((290,500),(290,475))`）、`..._left`（`((250,500),(250,475))`）、`test_horizontal_power_pin_lead_starts_along_escape`（`((290,500),(290,525))`）。
- M1 下仍绿的断言：containment（竖直直挂不触发 M1）与 `..._joint`（该端到端电路 GND 旗经 `_lead_lane_reservations` → `_flag_pin_lead` 落位，本身已沿水平 `escape` 出脚，因此 `s22_defects==[]` 在 M1 下保持绿；S-20/hard/min_text_gap 同理）。
- M2（把守卫条件强制 `False`）：`quick-2c3a6a6bad` → exit 1，`1 failed, 11 passed in 3.06s`。失败 nodeid：`test_vertical_aligned_ground_pin_keeps_straight_lead`，lead 变为 `((400.0, 500.0), (400.0, 470.0))`（落到 `_flag_pin_lead` 首档 `FLAG_LEAD=30`，而非原 `FLAG_JOG=25`）。M2 下水平 3 条仍绿，因为 `_flag_pin_lead` 本就沿 `escape` 出脚。
- 每次变异后均从变异前 `Copy-Item` 备份还原，SHA-256 两次核对均为 `True`；还原后复跑 `quick-7734d98450` → `12 passed in 2.96s`。