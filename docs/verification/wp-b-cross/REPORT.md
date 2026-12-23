# wp-b-cross 验证报告：岛旗 stub 外来导线正交叉漏判最小通用修复

## ① 根因与修改代码行说明

- 任务 worktree：`E:/boardwise/.tmp_wt/wp-b-cross`；分支 `task/wp-b-cross`；基线 `base_sha` = `1f093d9131719b3152fa00e00b2f16297926023f`（开工时 `git status --porcelain` 为空）。
- 原始文件 SHA-256 备份于 `.tmp_wp_a/`（gitignored）：`src/boardwise/engines/islandlayout.py` = `29357FEBFA47ABFC355DCA637E161DB3AEE23D2DAA62EA4374E4B60D345D483D`；`tests/test_700p_stub_lead.py` = `1467708B44BCA25A51005423BCDD4757FD94A5630B9F8BE9709D1CADFC3F633C`。
- **根因（scout 假设成立，属于 brief 的 (a) 情形）**：`src/boardwise/engines/islandlayout.py` 的 `_stub_leg_hits`（基线 6613 行定义）返回 6 元组的首旗（flag 0）原在 6661 行为 `any(_on_run(a, b, far) for a, b in foreign_runs)`，只判路径远端点 `far` 是否落在外来导线上（防 `far` T 接导致电气误连），**漏判 `legs` 各腿与 `foreign_runs` 之间严格在线段内部的 S-11 正交叉**。
- **V1 `(165,232)` 交叉的因果路径实证**（非路径未调或被短路）：探针 monkeypatch `_stub_leg_hits` 与 `_name_one_net`（`.tmp_wp_a/trace2_records.json`）实测：交叉导线是 `clamp` 岛（整体平移到 `(140,210)`）内 `R15.2` 的 HVDC 旗 stub。在 `_name_one_net` 内层 `_stub_cost`（原 6916 行调用点）以岛局部坐标调用 `_stub_leg_hits`：`legs=[((25.0,0.0),(25.0,30.0))]`、`far=(25.0,30.0)`，`foreign_runs` 中确有 CLAMP 水平段 `((110.0,22.0),(-20.0,22.0))`；`_true_crossing` 为 `True`（交点局部 `(25,22)`），但函数返回 `(False, False, False, False, False, False)`，使 `_stub_cost` 的 `key[:-1]` 全零被当成 clear 收进 `clear` 并选中（reach 62、94 同理也报全 False）。映射到全局即 HVDC stub `(165,210)→(165,240)` 穿过 CLAMP 水平边 `(250,232)→(120,232)`，交点 `(165,232)` 严格在两条线段内部且 `far=(165,240)` 不在 CLAMP 线上。
- **最小修改（仅 `src/boardwise/engines/islandlayout.py`，11 增 1 删）**：
  - 在 `_stub_leg_hits` flag 0（修改后位于 6665–6670 行）**追加** `_true_crossing(a, b, s, t)` 对 `legs × foreign_runs` 的判据，同时保留原 `_on_run(a, b, far)` 项：
    ```python
    any(_on_run(a, b, far) for a, b in foreign_runs)
    or any(
        _true_crossing(a, b, s, t)
        for a, b in legs
        for s, t in foreign_runs
    ),
    ```
  - docstring 追加 5 行说明 flag 0 同时拒绝 S-11 正交叉、端点搭接按 `_true_crossing` 合同不算交叉（修改后 6655–6659 行）。
  - 返回元组仍为 6 个元素、槽位顺序不变（`test_700p_stub_lead.py` 与 `test_700q_statement_gap.py` 的六旗合同不动），`_stub_cost` 九键顺序不变。flag 0 同时被三处生产逻辑消费：`_stub_cost` 的 `key[0]` 排序键、`not any(key[:-1])` 的 clear 判定、以及 bent 路径首腿 `if any(_stub_leg_hits(...)): continue`（原 7117 行）硬跳过。纯几何通用，无网名/器件/坐标特判，未改任何阈值、容差或 budget 常量。

## ② V1/V2 真实输入离线回放前后对照

回放脚本 `.tmp_wp_a/replay.py`（同内容可移植副本已随分支提交为 `replay.py`）：首行断言 `boardwise.__file__` 位于本 worktree `src` 下（实测解析为 `E:\boardwise\.tmp_wt\wp-b-cross\src\boardwise\__init__.py`），子进程 `PYTHONPATH` 指向本 worktree `src`；CLI 参数与 scout A 完全一致（`draw compile --page-box 0,0,1170,825`，默认 budget/seed），量尺复用 `readability.check`、`dc.island_gate_violations`、`rd.derive_netlist`、`_axis_stem_defects` 等同一批生产尺。

| 读数 | V1 改前 | V1 改后 | V2 改前 | V2 改后 |
| --- | --- | --- | --- | --- |
| `ok` | True | True | True | True |
| `cand`（`len(candidates)`） | 1 | 1 | 1 | 1 |
| S-11 `cross`（`soft_metrics.crossings`） | 1 | **0** | 1 | **0** |
| 交叉坐标/来源 | `segments[23] x segments[26] at (165, 232)`（CLAMP × HVDC） | 无 | `segments[15] x segments[18] at (165, 232)`（CLAMP × HVDC） | 无 |
| S-22 缺陷数 | 17 | 17（未变） | 17 | 17（未变） |
| 声明脚连通（`passed_pins/declared_pins`） | 44/44 | 44/44 | 44/44 | 44/44 |
| T1.2 / T1.5 未用脚各自独立（`both_nc_independent`） | True | True | True | True |
| 岛闸硬拒 / 容差（`island_gate_hard/tol`） | 0 / 0 | 0 / 0 | 0 / 0 | 0 / 0 |
| `readability` 硬违规总数（含文字硬） | 0（文字硬 0） | 0（文字硬 0） | 0（文字硬 0） | 0（文字硬 0） |
| 文字压（text bbox 严格重叠对） | 0 | 0 | 0 | 0 |
| 文字压脚数（`text_pin_strict_press`） | 0 | 0 | 0 | 0 |
| 线段穿字（`seg_text_hits`） | 0 | 0 | 0 | 0 |
| 弯数 `bends` | 12 | 12 | 9 | 9 |
| 线长 `wire_length` | 3025 | 3025 | 1843 | 1843 |
| `min_text_gap` soft reasons 条数 | 3 | 3（与改前相同） | 3 | 3（与改前相同） |
| 参考尺 `continuous_pairs_ok`（10 对） | 10（未连续：`opto to compensation`） | 10（未连续：`opto to compensation`，未变） | 10（未连续：`sample at output`） | 10（未连续：`sample at output`，未变） |

- **几何变化解释**（线段数 V1 35→35、V2 37→37）：修复后 `R15.2` 的 HVDC 旗 stub 改选不跨 CLAMP 导线的方向，仍为 30 单位净长直线。以 V1 为例：HVDC stub 由全局 `[(165,210),(165,240)]` 变为 `[(165,245),(165,215)]`（针尖随岛打包整体上移/下移 35 到 `(165,245)`，stub 向 `y=215` 伸展），CLAMP 跨接段相应由 `[(250,210),(250,232),(120,232),(120,210)]` 变为 `[(250,245),(250,267),(120,267),(120,245)]`，水平段在 `y=267` 而 HVDC stub 终止于 `y=215`，不再相交；总线长与弯数均不变。
- **如实记录未顺带改动的缺口**：S-22 仍为 17 条（`islandlayout.py:269` `stub=30` 与 `:5727` 折线问题，按任务书留给后续波次）；V1 的 C10–U5（`opto to compensation`）与 V2 的 R7–C11（`sample at output`）参考实线连续缺口与改前逐字一致，未因本修复改善也未恶化。完整前后 JSON 见同目录 `evidence_summary.json`。

## ③ 先红后绿测试与 `run-tests` 原始汇总行

统一命令前缀：`E:/boardwise/.venv/Scripts/python.exe -X utf8 -B tools/swarm_task.py run-tests --repo E:/boardwise/.tmp_wt/wp-b-cross --timeout-seconds 600`（下文各条命令均为该前缀 + 所列 `--mode ...` 参数；`--mode focused` 严格一次一个文件，未直调 pytest）。

### 3.1 先红（未改源码，仅纯追加 T1/T2/T3 到 `tests/test_700p_stub_lead.py` 末尾；`git diff --numstat` 显示该文件 `132 0`，0 删除行）

- 命令参数：`--mode focused tests/test_700p_stub_lead.py`
- 原始汇总行：`2 failed, 6 passed in 0.47s`（`L1 focused failed  1.72s  ...focused-4dab93e244...`）。
- 变红用例与原始断言失败行：
  - `FAILED tests/test_700p_stub_lead.py::test_stub_leg_true_crossing_with_foreign_run_is_refused`（T1）：
    `E       AssertionError: (False, False, False, False, False, False)` / `E       assert False is True` / `tests\test_700p_stub_lead.py:240: AssertionError`（即 `assert hits[0] is True, hits`）。
  - `FAILED tests/test_700p_stub_lead.py::test_name_one_net_avoids_foreign_run_crossing_and_consumes_stub_leg_hits`（T3）：
    `E       AssertionError: ([[(1045.0, 240.0), (1015.0, 240.0)]], ...)` / `tests\test_700p_stub_lead.py:349: AssertionError`（`assert crossings == []` 失败，证明生产 `_name_one_net` 当时确实选出穿外来线的 stub，且 spy 证实 `_stub_leg_hits` 被调用）。
- 当时即绿：T2（`test_stub_leg_endpoint_touch_is_not_a_true_crossing`，负控）与 5 条旧测试（共 6 passed）。追加后用 `Select-String` 核对三个新函数名各出现 1 次（防重复追加）。

### 3.2 改后及关联回归逐文件实测

| 命令参数（接统一前缀） | 原始 pytest 汇总行原文 | L1 focused 结果行 |
| --- | --- | --- |
| `--mode focused tests/test_700p_stub_lead.py` | `8 passed in 0.27s` | `L1 focused passed  0.82s`（`focused-ab80446916`） |
| `--mode focused tests/test_530c_island_routing.py` | `18 passed in 8.90s` | `L1 focused passed  9.47s`（`focused-6c5175e778`） |
| `--mode focused tests/test_542_horizontal_label_carriers.py` | `10 passed in 2.90s` | `L1 focused passed  3.48s`（`focused-16c80beaab`） |
| `--mode focused tests/test_712e_flag_escape.py` | `6 passed in 0.14s` | `L1 focused passed  0.69s`（`focused-25b5cf5995`） |
| `--mode focused tests/test_712e_flag_regression.py` | `5 passed in 0.13s` | `L1 focused passed  0.7s`（`focused-de0379a100`） |
| `--mode focused tests/test_068d_native_flags.py` | `4 passed in 1.57s` | `L1 focused passed  2.13s`（`focused-b9d58588bf`） |
| `--mode focused tests/test_700b_island_sibling_pin.py` | `8 passed in 0.16s` | `L1 focused passed  0.73s`（`focused-59e26275cc`） |
| `--mode focused tests/test_700q_statement_gap.py` | `2 failed, 5 passed in 0.33s` | `L1 focused failed  0.89s`（`focused-73e7536b5e`） |
| `--mode focused tests/test_700q_led_a_carrier.py` | `3 errors in 0.35s` | `L1 focused failed  0.92s`（`focused-c2b09902cc`） |

### 3.3 两个 `test_700q_*` 文件红项归属核对（基线既有环境缺文件，非本批引入）

- 失败原文均为 fixture / `CircuitSpec.load` 阶段 `FileNotFoundError`：`No such file or directory: 'E:\\boardwise\\.tmp_wt\\wp-b-cross\\evidence\\700n\\synthetic.circuit.json'`（`test_700q_statement_gap.py` 挂在 `test_the_variant_page_has_no_s21_text_gap`、`test_the_original_page_drops_s21_but_keeps_s11_and_q1_rot0`；`test_700q_led_a_carrier.py` 3 条用例全部 `ERROR at setup`）。失败发生在读取磁盘夹具阶段，尚未调用任何 `islandlayout` 选位代码。
- 该文件在主仓 `E:/boardwise/evidence/700n/synthetic.circuit.json` 存在（已核 `True`），但因 `evidence/` 被 gitignore 而不随 worktree 带出（worktree 内 `False`）。
- 按纪律用 `.tmp_wp_a/islandlayout.py.orig` 字节在 Python `try/finally` 中临时恢复源码（恢复后断言 SHA-256 == 修后 `b1509841...`）重跑这两个文件，**未改基线同样失败**：`test_700q_statement_gap.py` 为 `2 failed, 5 passed in 0.49s`，`test_700q_led_a_carrier.py` 为同样的 3 个 `FileNotFoundError` `ERROR`（原始输出保存在 `.tmp_wp_a/baseline_test_700q_statement_gap.out.txt`、`.tmp_wp_a/baseline_test_700q_led_a_carrier.out.txt`）。全程未修改/删除任何旧测试断言，也未向 worktree `evidence/` 写入任何文件。

## ④ 变异验证（M1/M2）与 SHA-256 恢复证据

- 变异脚本 `.tmp_wp_a/mutations.py`（单进程串行执行子进程，每个子进程 `timeout=300`）：先把修后 `islandlayout.py` 字节备份为 `.tmp_wp_a/islandlayout.py.fixed`，每次变异在 `try/finally` 中以 `SRC.write_bytes(fixed_bytes)` 恢复并 `assert sha256 == fixed_sha`，禁用 `git checkout --` / `git restore`。
- 修后文件 SHA-256：`b150984141d9653ae6262a7dd0fd83eb8247b4f8537992e34947fdcd586c2d7e`；M1/M2 结束后 `restored_sha256` = `b150984141d9653ae6262a7dd0fd83eb8247b4f8537992e34947fdcd586c2d7e`（完全一致）；恢复后复跑 `--mode focused tests/test_700p_stub_lead.py` 得 `8 passed in 0.27s`（`L1 focused passed  0.82s`，`focused-423a7c9e5f`）。

### M1：撤掉正交叉修复（恢复原 6661 行只查 `_on_run(far)`）

- 变异体 SHA-256：`46e15036c951d6cacaf924337c22603c49cf4bed3b64974d5025872c26dec4e1`；`run-tests --mode focused tests/test_700p_stub_lead.py` 退出码 1，原始汇总行：`2 failed, 6 passed in 0.32s`。
- **变红断言**：
  - T1：`assert hits[0] is True, hits`（`tests\test_700p_stub_lead.py:240`），`E       AssertionError: (False, False, False, False, False, False)`（T1 后续折腿断言因首断言先失败未执行，如实说明）。
  - T3：`assert crossings == [], (paths, crossings)`（`tests\test_700p_stub_lead.py:349`），实得所选路径 `[[(1045.0, 240.0), (1015.0, 240.0)]]` 穿过 `((1030.0, 200.0), (1030.0, 280.0))`。
- **M1 下仍绿的断言（明确披露）**：
  - T2 全部断言（`test_stub_leg_endpoint_touch_is_not_a_true_crossing` 中 `hits_a == (False,)*6`、`hits_b == (False,)*6`、`far_on[0] is True`）：T2 是端点搭接负控，M1 撤掉正交叉判据后这些端点情形本来就不报 flag 0，故 T2 在 M1 下保持绿是设计使然（T2 由 M2 负责变红）。
  - 5 条旧测试全部断言（`test_a_stub_along_a_lead_is_not_clear`、`test_without_leads_the_six_flags_are_what_they_were`、`test_the_other_five_flags_keep_their_positions`、`test_a_clear_way_out_that_does_not_ride_the_lead_is_taken`、`test_with_no_other_way_out_the_stub_is_kept_and_says_so`）：旧测试钉的是引脚引线重叠、`far` 落线、针尖/体框/文字六旗位置与引线回退语义，均未覆盖「`far` 不在外来线上时腿中段正交叉」这一缺口，正对应 548K 型恒绿盲区。

### M2：把正交叉判据过度放宽为含端点接触的相交判定

- 变异方式：把 `_true_crossing`（5342 行定义，5366 行返回式）的 `return x_low + 1e-9 < x < x_high - 1e-9 and y_low + 1e-9 < y < y_high - 1e-9` 替换为 `return x_low - 1e-9 <= x <= x_high + 1e-9 and y_low - 1e-9 <= y <= y_high + 1e-9`。
- 变异体 SHA-256：`57933202d5d8ccc3ad1e6e466e1281a7887c243c296a2a444d11b05207d19892`；`run-tests --mode focused tests/test_700p_stub_lead.py` 退出码 1，原始汇总行：`2 failed, 6 passed in 0.32s`。
- **变红断言**：
  - T2：`assert hits_a == (False, False, False, False, False, False), hits_a`（`tests\test_700p_stub_lead.py:277`），实得 `E       AssertionError: (True, False, False, False, False, False)`——证明 T2 的 (a) 外来线端点搭在腿内部负控确实由本判据钉住，不是空转（line 277 先失败后，T2 的 (b) L 共端点与 (c) `far` 落线断言当轮未执行到，如实披露）。
  - T3：`assert crossings == []`（`tests\test_700p_stub_lead.py:349`）：M2 全局替换了 `_true_crossing` 函数体，T3 用来测量选中路径是否交叉的 `il._true_crossing` 也同步变成含端点判定，于是把所选路径（含折线 `[(1045,240),(1045,270),(1080,270)]`）的端点相接也计入交叉列表而触发断言。
- **M2 下仍绿的断言（明确披露）**：
  - T1 全部断言（内部正交叉在放宽判据下仍为 True，符合预期）。
  - 5 条旧测试全部断言（旧测试同样没有钉「端点相接不算 `_true_crossing` 交叉」这一负控，故 M2 只能靠新增 T2 拦截）。

## ⑤ 未做项、已知剩余缺口与边界

1. **S-22 的 17 条岛旗引线折线未改**（`islandlayout.py:269` `stub=30` 与 `:5727` 折线逻辑，改前改后均 17 条），按任务书严格留给后续独立波次。
2. **V1 的 C10–U5 实线缺口与 V2 的 R7–C11 实线缺口未改**：`continuous_pairs` 参考尺中的 `opto to compensation`（V1）与 `sample at output`（V2）在改前改后均未物理实线连续（跨岛/连接仍由旗标或标签表达），本批未触碰布线器或分岛逻辑。
3. **本 worker 仅授权 L0/L1**：未运行 `release`（L2）或 `full`（L3），未使用 `--approve-repeat`；Lead 合入后需在其侧完成 L2 与独立变异复核。
4. **worktree 本地证据缺失的既有红**：`tests/test_700q_statement_gap.py` 与 `tests/test_700q_led_a_carrier.py` 依赖 gitignored 的 `evidence/700n/synthetic.circuit.json`，在本 worktree 基线与改后同样失败；主仓该文件存在，建议 Lead 在主仓集成后复跑这两文件确认。
5. **纯离线纪律**：全程未启动 bridge daemon、未连接编辑器/61190、未跑 `bridge-real`、未 `push`/`merge`/`rebase`、未改 `main`；未使用 `rm`/`Remove-Item`/`unlink` 等删除命令；未进入隔壁 `wp-b-mcu-rel` worktree；所有探针/变异/pytest 子进程均为同步限时执行并已退出，无遗留后台进程。`.tmp_wp_a/` 全部保留供 Lead 复核（gitignored，不提交）。
