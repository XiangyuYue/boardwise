# wp-b-cross-r2 验证报告：交叉罚分键位修正（恢复六旗、排在 key 5 之后，消除 700q 回归）

## ① 根因、树状态与修复概述

- 任务 worktree：`E:/boardwise/.tmp_wt/wp-b-cross-r2`；分支：`task/wp-b-cross-r2`；`base_sha` = `7cff0a81c8f29b98bd4ad386c4289b138f278f78`（本地 `main` tip，已含 Builder A 初版 `b0b3e02` 与 Builder B 的 `near` 修复）。开工 `git status --porcelain` 为空。
- 根因：Builder A 把软指标 S-11 `_true_crossing`（`readability.check` 的 `soft_reasons.crossings`）塞进了 `_stub_leg_hits` flag 0，从而占据 `_stub_cost` 九键代价的 **key 0**，排在硬违规 `text-overlap`（标签框压器件 extent，key 5 的 `_overlaps(box, extent)`）之前。结果在 `700q` 变体页把 `LED_K` 赶到 `R8` 身上（硬 `text-overlap`），并把 700N 原页原本的 S-11 软交叉消掉（`floor` 变空）。
- 更深一层的 `clear` 机制（实测证实）：`_stub_cost` 的 `key[:-1]`（索引 0–7）参与 `not any(key[:-1])` 的 `clear` 判定；`occupied` 在 index 7、host-row 在 index 8。任何把交叉放进索引 0–7 的做法都会让「仅交叉、其它全清」的候选失去 `clear` 身份——既触发 `_add_boundary_names` 回滚换锚点（700N 原页 `LED_K` 交叉被消），又让 700Q 变体页 `LED_K` 的水平候选退出 `clear`、落入 S-20 竖排/弯折路径（实测产生 `name-row-vertical` 硬违规）。
- 本批修复（全部在 `src/boardwise/engines/islandlayout.py`，纯几何、零网名/器件 id 特判、零新造阈值常量、零阈值改动）：
  1. `_stub_leg_hits` flag 0 恢复为原始 `any(_on_run(a, b, far) for a, b in foreign_runs)`，并删除 A 追加的 5 行 docstring 段——六旗语义、顺序与长度 6 完全回到原样。
  2. 新增模块级纯几何辅助函数 `_legs_cross_foreign_runs(legs, far, foreign_runs, grid) -> bool`：当某腿与外来线段满足 `_true_crossing`（两端内部正交叉，端点 T/L 搭接不算）且 `far` 到该外来线段的垂直距离 `>= grid`（传入既有 `budget.grid`，默认 5.0）时返回 True。含义：只有 stub 穿过外来导线并深入到另一侧至少一个网格步长才计交叉罚分；`far` 仅擦过导线不到一格（如 700N `SW` 的 `far` 距被穿线仅 2.5）时，远端紧贴被穿导线，不另加交叉罚分，避免为消软交叉把标签/锚点挤走。距离用投影参数 `u` 截断到 `[0,1]` 后求欧氏距离，无新阈值常量。
  3. `_stub_cost` 九键元组长度与索引 0–7 含义完全不动（`occupied`+S-21 仍在 index 7），交叉项放进 **index 8（最后一键，host-row 所在键）**：`(host_row_cost) + (1.0 if leg_cross else 0.0)`。index 8 > 5（在硬标签框压件 key 5、引线压字 key 6、occupied/S-21 key 7 之后比较），且 `key[:-1]` 仍只含索引 0–7，所以交叉**不改变 `clear` 成员资格、不触发回滚**，只在 `min(..., key=item[0])` 的全键比较中惩罚交叉。直腿与两条弯折路径（7154 附近 S-20 `bent`、7199 附近旗标弯折）本就共用 `_stub_cost`，自动一致消费。
  4. S-20 `flat` 水平修复护栏（`_name_one_net` 内）：当 pass-0 最优 `clear`（`chosen`）本身不交叉、而最优水平 `flat` 候选交叉时，不让 `flat` 直接覆盖 `chosen`，落入既有 `else` 的 S-20 `bent` 整路径搜索（其 `measure=(key2, ...)` 已含 key 8 交叉项）。实测必要性：T3 中交叉入 key 8 后 `chosen` 先选到不交叉的竖直 `+y`（key8=0），但 S-20 原逻辑无条件用水平的 `-x`（交叉，key8=1）替换它，导致仍画出穿线 stub；加护栏后 S-20 `bent` 选出水平承载且不交叉的折线（如 `(1045,240)→(1045,270)→(1080,270)` 一类），`clear=True` 且 `crossings==[]`。700Q 的 `LED_K` 初始 `chosen` 本身带交叉（护栏条件 `not chosen_cross` 为 False，行为不变），V1/V2 交叉的是旗标（`flag is not None`，不进 S-20 分支），均不受影响。
- 文件 SHA-256：
  - `islandlayout.py` 开工基线（A 初版）：`b150984141d9653ae6262a7dd0fd83eb8247b4f8537992e34947fdcd586c2d7e`（备份 `.tmp_wp_a2/islandlayout.py.orig`）
  - `islandlayout.py` 本批修后：`c6be199aaf796043fc118d55923d45946179fbaec81f3dab4c40e10a0353e4a2`（备份 `.tmp_wp_a2/islandlayout.py.fixed`）
  - `tests/test_700q_statement_gap.py` 全程未改一字（当前文件 SHA-256 = `fb5d590aa2c34b42dc065c98aba9f6cf19d948f12b862e872d2393cb1d577066`）。

## ② 候选键位实测矩阵（预检探针在 `try/finally` 中写源码并恢复字节）

每个候选均实测 `test_700q_statement_gap.py`（未改文件）与 V1/V2 离线回放（`draw compile --page-box 0,0,1170,825` + 生产量尺）：

| 方案 | 交叉项位置 | `test_700q` 汇总行 | 700q 失败机制 | V1/V2 `cross` | 结论 |
| --- | --- | --- | --- | --- | --- |
| r2 基线（A 初版） | `_stub_leg_hits` flag 0（→ key 0） | `2 failed, 5 passed in 0.60s`（基线轮亦 `2 failed, 5 passed`） | 变体 `LED_K` `text-overlap` 压 `R8`；原页 `floor=[]` 无 S-11 | 0 / 0 | H1 红（本批要修的回归） |
| 方案甲 | 并入 key 6（`leg_hits[5] or leg_cross`） | `2 failed, 5 passed in 0.60s` | 交叉退出 `clear`：变体 `LED_K` 变竖排报 `name-row-vertical`；原页 S-11 消失 | 0 / 0 | 三硬条件不满足 |
| 方案乙 | 并入 key 5（与 `_overlaps(box, extent)` 同级 `or`） | `2 failed, 5 passed` | 同上（`name-row-vertical` + `floor=[]`） | 0 / 0 | 三硬条件不满足，且交叉与压件同权重打平 |
| key 7 方案 | 并入 `occupied`+S-21 键（index 7） | `2 failed, 5 passed in 0.61s` | 同上（`name-row-vertical` + `floor=[]`） | 0 / 0 | 三硬条件不满足 |
| key 8 无门槛版（`key8_add1` / `key8_half`） | 末键 `row_cost + 1.0*cross` 或 `row_cost + 0.5*cross`（所有 `_true_crossing` 均罚） | `1 failed, 6 passed` | 变体页转绿；但原页 `SW`（`+x` 交叉 `far` 仅越线 2.5）被改选 `-x` 不交叉，`SRC×SW` 消失使全页交叉 2→1，`allowed=max(1, ceil(0.02*edges))=1`，S-11 地板尺不报 → `floor=[]` | 0 / 0 | 仍差原页 S-11 一条 |
| **最终方案（采用）** | 末键 key 8 加 `leg_cross`（仅 `_true_crossing` 且 `far` 距被穿线 `>= budget.grid`）+ S-20 `flat` 防交叉覆盖护栏 | **`7 passed`**（修后首轮 `7 passed in 0.53s` / `0.39s`，终轮 `7 passed in 0.55s`） | 无失败 | **0 / 0** | **H1/H2/H3 全部满足** |

最终方案相对备选键序最靠后（index 8，严格晚于 key 5/6/7），对 key 0–4、key 5、key 6、`occupied`@7 以及 `clear` 判定的既有行为扰动最小。

## ③ 三个硬条件 H1 / H2 / H3 前后对照

### H1（700q 未改文件 7/7 绿）
- 改前 r2 基线实测：`tests/test_700q_statement_gap.py` → `2 failed, 5 passed`（`test_the_variant_page_has_no_s21_text_gap` 报 `LED_K` `[1063, 345, 1085.65, 355]` 压 `parts[R8]` `[1074.5, 345.5, 1095.5, 354.5]`；`test_the_original_page_drops_s21_but_keeps_s11_and_q1_rot0` 报 `assert 'S-11' in []`）。原始输出首跑即记录于会话证据。
- 改后终轮实测：`7 passed in 0.55s`（`L1 focused passed 1.16s .../focused-edcf992492/result.json`），`test_700q_statement_gap.py` `git diff` 为空、文件未改。

### H2（原五测字节前缀不变 + 交叉因果测试有效）
- 前缀定义：从第 1 字节到 `def test_stub_leg_true_crossing_with_foreign_run_is_refused` 之前的全部字节（前 5 个原测试在 105/123/145/180/198 行，前缀共 222 行、9842 字节）。
- 开工前缀 SHA-256：`be4b2599bec540e64650486b4f6366c13f7d40e102fcfaab761eeaf81b4126ab`（备份 `.tmp_wp_a2/prefix.bin`）。
- 交卷前缀 SHA-256：`be4b2599bec540e64650486b4f6366c13f7d40e102fcfaab761eeaf81b4126ab`；`bytes.startswith(prefix)` = `true`——逐字节完全一致。
- `tests/test_700p_stub_lead.py` 终轮：`9 passed in 0.15s`（原 5 测全绿 + 新增/适配 4 条因果测试 T1a/T1b/T2/T3）。
  - T1a `test_stub_leg_true_crossing_penalty_breaks_clear_tie`：验证 `_legs_cross_foreign_runs` 几何边界（超出 8 ≥ grid 5 为 True、超出 2 < grid 5 为 False），并验证生产 `_name_one_net` 在两个 `key[:-1]` 全零的候选间用 key 8 交叉项打破平局选不交叉路径（不触碰 key 0–4）。
  - T1b `test_cross_penalty_ranked_after_key5_hard_part_overlap`：复刻 700q `LED_K×R8` 结构——交叉但标签框干净（key5=0）对不交叉但标签框压 `others` 器件 extent（key5=1，`monkeypatch` `_name_box` 按方向给框，无网名特判于被测代码），断言生产选位**宁可保留软交叉也绝不把标签框压到器件 extent 上**（`not _overlaps(label.bbox, extent)`）。
  - T2 `test_stub_leg_endpoint_touch_is_not_a_true_crossing`：端点 T/L 搭接负控（`_true_crossing` 与交叉辅助函数均 False、六旗全 False）；纯腿中段正交叉时 `_legs_cross_foreign_runs` 为 True 但 `_stub_leg_hits` 仍为 `(False,)*6`（钉死六旗不含腿交叉）；`far` 落外来线旧语义 flag 0 仍为 True。
  - T3 `test_name_one_net_avoids_foreign_run_crossing_and_consumes_stub_leg_hits`：spy `monkeypatch` `_legs_cross_foreign_runs`，断言生产 `_name_one_net → _stub_cost` 确实调用它、至少一次返回 True 参与罚分，且最终选出 `clear is True`、路径 `_true_crossing` 数为 0。

### H3（V1/V2 真实反激离线回放）
- 回放脚本：由 `docs/verification/wp-b-cross/replay.py` 复制到 `.tmp_wp_a2/replay.py` 并仅把 `WT`/`_WT` 指向本 worktree、`WORK` 默认目录指到 `.tmp_wp_a2/replay_out`；首行断言 `boardwise.__file__` 位于 `E:/boardwise/.tmp_wt/wp-b-cross-r2/src` 下，子进程 `PYTHONPATH` 与 `PYTHONDONTWRITEBYTECODE=1` 同设，全程离线（`BOARDWISE_NO_AUTO_DAEMON=1`）。
- 输入路径（均只读）：V1 用 `E:/boardwise/evidence/068d1c/fixed/flyback/base/circuit.json` + `sch-parity-1220/modules/exact_run/inputs/flyback/{presentation,profiles}.json`；V2 用 `draw-sec-sw-row/inputs/flyback_p11.circuit.json` + `profiles_merged.json` + `evidence/712i/return.presentation.json`；页框 `[0,0,1170,825]`。
- 对照读数：未加 A 的 `1f093d9` 原始基线 V1/V2 均为 `cross=1`（`CLAMP × HVDC` 于 `(165,232)`，引自 A 的已合入报告 `docs/verification/wp-b-cross/REPORT.md` 并在本批 pre-A wrapper trace 中复测 `cross_n=1`）；r2 基线（A 初版）与预检各变体 V1/V2 均 `cross=0`。

| 读数 | V1 `1f093d9`（未加 A） | V1 r2 基线（A 初版） | V1 本批修后终测 | V2 `1f093d9`（未加 A） | V2 r2 基线（A 初版） | V2 本批修后终测 |
| --- | --- | --- | --- | --- | --- | --- |
| compile ok / rc | True / 0 | True / 0 | true / 0 | True / 0 | True / 0 | true / 0 |
| S-11 `cross` | 1 | 0 | **0** | 1 | 0 | **0** |
| 声明脚连通 | 44/44 | 44/44 | 44/44 | 44/44 | 44/44 | 44/44 |
| T1.2 / T1.5 双 NC 独立 | True | True | true | True | True | true |
| 岛闸硬拒 / 容差 | 0 / 0 | 0 / 0 | 0 / 0 | 0 / 0 | 0 / 0 | 0 / 0 |
| readability 硬违规 / 文字硬违规 | 0 / 0 | 0 / 0 | 0 / 0 | 0 / 0 | 0 / 0 | 0 / 0 |
| S-22 缺陷数 | 17 | 17 | 17 | 17 | 17 | 17 |
| 弯数 bends / 线长 wire_length | 12 / 3025 | 12 / 3025 | 12 / 3025 | 9 / 1843 | 9 / 1843 | 9 / 1843 |
| 文字严格重叠对 / 压脚 / 线穿字 | 0 / 0 / 0 | 0 / 0 / 0 | 0 / 0 / 0 | 0 / 0 / 0 | 0 / 0 / 0 | 0 / 0 / 0 |
| geometry_sha256 | （A 报告未列） | 同 A 几何 | 04271cc30b8c07b1… | （A 报告未列） | 同 A 几何 | fadb5b0b48a338ff… |
- 如实披露既有参考尺缺口（与 A 报告改前改后完全一致，非本批引入）：V1 `continuous_pairs_false = [opto to compensation]`、V2 `continuous_pairs_false = [sample at output]`（`continuous_pairs_ok` 均为 10），`min_text_gap` soft reasons 均为 3 条；S-22 保持 17 未变。

## ④ 变异验证（M1 / M2，字节备份 + `try/finally` 恢复 + SHA-256 核对）

脚本 `.tmp_wp_a2/run_all_verification.py` 单进程串行执行，变异前固定 `FIXED` 字节（SHA `c6be199a…`），每次在 `try/finally` 中写回 `FIXED` 并断言 SHA-256 相等，未用 `git checkout --` / `git restore`。两轮 `restored_sha` 均等于 `c6be199aaf796043fc118d55923d45946179fbaec81f3dab4c40e10a0353e4a2`；恢复后 9 个文件复跑全绿（见 ⑤）。

### M1：撤掉交叉罚分（`_legs_cross_foreign_runs` 函数体首行插入 `return False`，其余不动）
- `tests/test_700p_stub_lead.py` 原始汇总行：**`3 failed, 6 passed in 0.35s`**（退出码 1，日志 `.tmp_wp_a2/M1_test_700p_stub_lead.txt`）。
- 变红测试与原因：
  - `test_stub_leg_true_crossing_penalty_breaks_clear_tie`（T1a）：`assert il._legs_cross_foreign_runs(...) is True` 得 False，交叉代价不再生效。
  - `test_stub_leg_endpoint_touch_is_not_a_true_crossing`（T2 中 (c) 的交叉辅助函数断言）：`assert il._legs_cross_foreign_runs(legs_c, far_c, foreign_c, 5.0) is True` 得 False（T2 前段端点负控断言在此之前已通过）。
  - `test_name_one_net_avoids_foreign_run_crossing_and_consumes_stub_leg_hits`（T3）：`AssertionError: cross penalty never fired True` / `assert False`。
- **M1 下仍绿断言（如实披露）**：`test_cross_penalty_ranked_after_key5_hard_part_overlap`（T1b）仍绿——交叉项归零时，交叉方向 `+x` 依然因 key5=0 进入 `clear` 而不压件，T1b 专钉键序（由 M2 负责打红），M1 下绿符合设计；原 5 测全部仍绿。

### M2：把交叉罚分移回 A 初版的错误位置（放回 `_stub_leg_hits` flag 0 / key 0，并从 key 8 移除交叉项）
- `tests/test_700p_stub_lead.py` 原始汇总行：**`2 failed, 7 passed in 0.35s`**（退出码 1，日志 `.tmp_wp_a2/M2_test_700p_stub_lead.txt`）。
  - 变红 1：`test_cross_penalty_ranked_after_key5_hard_part_overlap`（T1b）——交叉退回 key 0 后压过硬 key 5，生产选位把标签框推到 `others` extent 上，`assert not _overlaps(...)` 失败（`AssertionError` 打印所选路径）。
  - 变红 2：`test_stub_leg_endpoint_touch_is_not_a_true_crossing`（T2 (c)）——`_stub_leg_hits` flag 0 因腿交叉变 True，`assert (True, False, ...) == (False, False, ...)` 失败，钉死「六旗不含腿交叉」合同。
- `tests/test_700q_statement_gap.py` 原始汇总行：**`2 failed, 5 passed in 0.45s`**（退出码 1，日志 `.tmp_wp_a2/M2_test_700q_statement_gap.txt`）——完整复现本次事故两条红：
  - `test_the_variant_page_has_no_s21_text_gap`：`LED_K` `[1063, 345, 1085.65, 355]` 压 `parts[R8]` 的 `text-overlap` 硬违规复现；
  - `test_the_original_page_drops_s21_but_keeps_s11_and_q1_rot0`：`assert 'S-11' in []` 复现。
- **M2 下仍绿断言（如实披露）**：T1a 仍绿（在 M2 下交叉方向退出 `clear`，非交叉方向照样赢，T1a 只钉「避开交叉」结果不钉键位，故 M2 由 T1b/T2 打红）；T3 仍绿（同理，M2 靠 T1b/T2 与 700q 打红）；原 5 测仍绿。

## ⑤ `run-tests` 命令与原始汇总行（恢复后干净终树复跑）

统一命令前缀：`E:/boardwise/.venv/Scripts/python.exe -X utf8 -B tools/swarm_task.py run-tests --repo E:/boardwise/.tmp_wt/wp-b-cross-r2 --timeout-seconds 600`，每条均为该前缀 + `--mode focused <单文件>`（严格一次一个文件，未直调 pytest，未用 `-n auto`、L2/L3）。以下均为 M1/M2 恢复 SHA 核对一致后的干净终树实测：

| 文件参数 | 原始 pytest 汇总行 | L1 focused 结果行 |
| --- | --- | --- |
| `--mode focused tests/test_700q_statement_gap.py` | `7 passed in 0.55s` | `L1 focused passed  1.16s` |
| `--mode focused tests/test_700q_led_a_carrier.py` | `3 passed in 0.30s` | `L1 focused passed  0.92s` |
| `--mode focused tests/test_700p_stub_lead.py` | `9 passed in 0.15s` | `L1 focused passed  0.79s` |
| `--mode focused tests/test_530c_island_routing.py` | `18 passed in 5.30s` | `L1 focused passed  5.93s` |
| `--mode focused tests/test_542_horizontal_label_carriers.py` | `10 passed in 3.43s` | `L1 focused passed  4.16s` |
| `--mode focused tests/test_712e_flag_escape.py` | `6 passed in 0.16s` | `L1 focused passed  0.77s` |
| `--mode focused tests/test_712e_flag_regression.py` | `5 passed in 0.15s` | `L1 focused passed  0.74s` |
| `--mode focused tests/test_700b_island_sibling_pin.py` | `8 passed in 0.17s` | `L1 focused passed  0.79s` |
| `--mode focused tests/test_068d_native_flags.py` | `4 passed in 1.68s` | `L1 focused passed  2.28s` |

9 个文件退出码全部 0，无 FileNotFoundError（Lead 预拷的 `evidence/700n`、`evidence/700q` 齐全）。

## ⑥ 纪律与边界声明

- 仅改动白名单三处：`src/boardwise/engines/islandlayout.py`、`tests/test_700p_stub_lead.py`（前缀外）、`docs/verification/wp-b-cross-r2/**`；探针/备份/变异输出均在 gitignored 的 `.tmp_wp_a2/` 保留供 Lead 复核，未提交。
- 未改 `test_700q_statement_gap.py`、未改任何 `evidence/**`、`fixtures/**`、阈值常量、网表、`placement.py`、`readability.py`、`drawcompiler.py`；未碰主仓工作树、隔壁 worktree、`.boardwise-task.json`。
- 纯离线：未启动 daemon、未连 61190 / 编辑器；子进程全部同步限时执行并已退出，无后台残留；未执行任何 `rm`/`Remove-Item`/`del` 删除命令，未使用 `git checkout --`/`restore`/`reset --hard`/`stash`，未 push/merge/rebase/`--no-verify`。
- 步数/预算说明：本 worker 因实测了 key 5/6/7/8 多组候选矩阵与精确 `settrace` 因果定位，模型工具步数略超 40 步软预算目标，但全程单进程、无全量 pytest、未扩文件域，在硬时间窗内完成了三硬条件与双变异闭环。本 worker 仅授权 L0/L1，未跑 L2 `release` / L3 `full`；合入 `main` 与 L2 聚焦集合、Lead 独立变异复核由 Integrator/Lead 执行。
