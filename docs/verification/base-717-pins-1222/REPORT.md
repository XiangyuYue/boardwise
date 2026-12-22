# base-717-1222 — 717K 冻结重放与历史 provenance 清理报告

## 结论

14 项基线红全部来自同一个结构性错误：717H–717K 的实验把**当时的 Windows CRLF 工作树字节哈希**写进冻结证据，测试却拿**永远在演进的当前 `src/boardwise/engines/drawcompiler.py`** 去重算并强等。后续合法引擎演进（`d3616e3`、`7951472`、`7e99c04`、`127a5e4`、`e8af7d5`）既改了编译器/readability/svgpreview 字节，也改了候选数、坐标、线段、旗标旋转和 SVG 字节，因此这些测试同时误伤历史 provenance 与当前 fresh 几何。

本次没有修改任何冻结夹具、历史证据或生产源码（M1 临时变异除外，已还原）。修复后：

- `tests/test_717k_rc_mechanism_experiment.py`：**43 passed**，0 failed。
- `tests/test_doc_claims.py`：**118 passed, 2 skipped**，0 failed。
- 相邻行为基线 `tests/test_717i_local_seat_retry.py` 13 passed、`tests/test_717h_legal_lateral_row.py` 3 passed、`tests/test_agent_governance.py` 23 passed。

## 历史 commit 与字节哈希证据

用只读脚本遍历 `git rev-list --all -- src/boardwise/engines/drawcompiler.py`（93 个 commit）并以 `subprocess` 原始 bytes 计算 SHA-256：

- `60e2276da096f942b0f9ff71919ce5f0c52eb73c` 是 `k1.BASELINE_HEAD`/各 `recordedBaselineHead`，其 drawcompiler blob（LF）SHA-256 为 `1b287d4ec4725519b5b9462ba5e592dad145d1406d0537b48351aa63f51e89e2`，**不等于** 717I 记录值。
- `ee633d60abe73f02b129e6c05b2e6d730105f3ba` 与 `52109753d194c40fa2458586458b8ec4e862b656` 的 drawcompiler blob 相同：LF 原始字节 SHA-256 = `91299c0cb194ac544470d1778649f65c0802c18c824fe04b174dc2c7b822230a`（1,659,308 bytes）。这两处是 717I 编译器首次进入 git 的提交；`5210975` 同时提交了全部 `tests/fixtures/rc_replay/**`。
- 把该 LF blob 按 Windows 检出还原为 CRLF（`replace(b"\n", b"\r\n")`，1,694,847 bytes）后 SHA-256 = **`047cdfcd78ca6d241d21218bee84729de966948e8c9d8317df8b2fed8a2a00fe`**，与 717I/717K 记录完全一致。
- 在这份 CRLF 字节上按原 4 组 `(26569,15),(20810,156),(3415,6),(2148,5)` 删除（原偏移未改）后，1,687,014 bytes，SHA-256 = **`9148dd9b603429c2ef0d545ab9e04a0999ab418192354124d7f1c92579ac4bfd`**，与 717H 报告一致。
- 同法：`5210975` 的 `readability.py` CRLF SHA-256 = `305e19316ed59cdfae64e400c8e0f5a2f086ec5d950b7109b4db3530b64c23dc`；`svgpreview.py` CRLF SHA-256 = `036bdf73b16ed7ae01e84fc5b71f988dc8dae6979720c63a3164e7de1081d23c`；`drawapply.py` 的 LF git blob（及主仓当前 LF 文件）SHA-256 = `e7be80f99ebf38666ed2c76a41e39c25273f22d6b5233b1d64fdc1815a6ed42f`，其 CRLF 工作树字节（及原冻结保存值）SHA-256 = `79f1dce9403de6751a2b9270af9e1432a157c907712e3c9bec8e07ec57ebeaf7`。

**关键事实**：原期望哈希不是 git LF blob 的哈希，而是 717H–717K 在 Windows 上检出的 CRLF 工作树字节哈希。直接 `git show` 得 LF（`91299c…`），所以全历史扫描找不到 `047cdfcd…`；必须显式还原 CRLF 才能复现原常数。原测试的 4 组行号切片也是在 CRLF 字节上成立。历史 fixture 自 717K 提交后从未变过：`tests/fixtures/rc_replay/**` 全部 47 个文件与 `5210975` blob 字节相同。

## 717K 后导致几何演进的提交

`git log --oneline 5210975..HEAD -- src/boardwise/engines/drawcompiler.py src/boardwise/engines/placement.py src/boardwise/engines/router.py src/boardwise/engines/layout.py`：

| commit | 说明 |
|---|---|
| `d3616e3` | `feat(draw): add guarded shunt and label retries and lateral flag leads` |
| `7951472` | `fix(draw): check native flag connections and preserve verified plans on timeout` |
| `7e99c04` | `Merge drawing and schematic work through P3 with main` |
| `127a5e4` | `refactor(draw): retire automatic local-label second pass` |
| `e8af7d5` | `feat(draw): add core-pin column seating and attachment return stems` |

## fresh 与 717K 冻结保存差异（真实摘要）

不是“仅哈希不同”。当前 fresh 编译相对 717K 冻结记录的真实变化：

- **候选数**：每个臂由 2–3 个变为 1 个（t0 2→1、t1 2→1、t2a 3→1、t2b 3→1、t3 3→1）；rejected 数相应由 4/3 变为 5。
- **几何哈希**：t0 `0bc7c712…`→`0fa88e69…`，t1 `03095db4…`→`20a6be6d…`，t2a `2a89718b…`→`cfd014e0…`，t2b `b8c40919…`→`9a859f61…`，t3 `0b21d118…`→`4a1ec78b…`。
- **坐标/线段**：collisionLedger bbox（如 t0 object 29 `(289,665,301,683)`→`(259,612,271,630)`）、P3 各网 path/direct/pointCount、P2 旗标位置与 rotation（GND 由混合变同形，VIN 由同形变混合；即 `sameShape` GND False→True、VIN True→False）、k5/k6 SVG 字节长度与内容均真实改变；k6 t3 rejection message 也随几何变化。
- 因此原“saved == fresh”整字典强等无法诚实保留；改为分层验证（见下）。

## 14 项逐项根因与修法

| # | 测试节点 | 根因 | 修法 |
|---|---|---|---|
| 1 | `test_k1_review_file_records_the_same_fresh_arms` | 当前 drawcompiler 哈希 vs 717I 历史 `047cdfcd…`；且 fresh 候选数/几何已变 | 历史 CRLF blob 钉 `047cdfcd…`；保留 schema/臂集合/源摘要/审计/零碰撞；saved 内部一致性；fresh 确定性与候选存在 |
| 2 | `test_k2_review_file_records_same_fresh_trace_and_k1_evidence_unchanged` | `k2.baseline()` 用当前 drawcompiler；`saved==fresh` 因候选数/事件序号/拒绝原因/几何变化而失败 | baseline 除 `drawcompilerSha256` 外逐项严格相等；该字段钉历史 CRLF blob；冻结夹具对 git blob；fresh/saved 各自候选结构与审计不变量；保留 k1 replay/review 当前哈希相等 |
| 3 | `test_k3_review_file_matches_fresh_replay_and_k1_k2_evidence_hashes` | drawcompiler 哈希；saved/fresh 全等失败于 arms 与 baseline.drawcompiler | 冻结夹具 blob 校验；除 arms 与 drawcompiler 外 review 静态部分严格相等；fresh 候选/审计不变量 + t2a 二次编译确定性；保留 k1/k2 证据哈希 |
| 4 | `test_k4_saved_review_matches_fresh_replay_and_baseline` | drawcompiler/readability 哈希；arms、M3/M4 候选、preservedPolicy.byArm 几何差异 | 两个哈希钉历史 CRLF blob；静态部分严格相等；M3/M4 options/拒绝真值/计数一致；byArm 长度与候选数一致；候选审计不变量 |
| 5 | `test_k5_p44_covers_every_candidate_with_fresh_recompute` | 硬编码 VIN `sameShape is True` 与 GND states `{True,False}`；当前合法演进使 VIN 混合、GND 同形 | 保留全部 P1–P4 重算与关系断言；改为收集所有带旗标网的 sameShape 状态并断言 `{True, False}`（关系式本身仍严格） |
| 6 | `test_k5_render_manifest_matches_fresh_layout_svg_and_png` | manifest geometry/SVG/layout 与 fresh 几何不等；drawcompiler/readability 已变 | manifest 对 5210975 blob；保留 settings/字体/尺度/pageBox/pixelSize/臂集合；保存几何对冻结 review、fresh 几何对 fresh review；layout/SVG 文件对 blob、XML 合法、同 run 二次渲染字节相等、PNG 尺寸校验 |
| 7 | `test_k5_saved_review_matches_fresh_replay_and_baseline` | saved==fresh 大面积几何差异；baseline drawcompiler/readability 变化 | 冻结夹具 blob；静态部分严格相等；saved P44 快照内部不变量；fresh 确定性；除两个历史哈希外 baseline 逐项当前文件哈希相等；历史哈希钉 CRLF blob |
| 8 | `test_k6b_default_bytes_match_k5_saved_and_empty_delivery` | 当前 SVG 几何字节 vs 717K 保存 SVG | 空/无 delivery_wires 等价与“delivery projection”不含保留；保存 SVG 对 5210975 blob；fresh 同 run 二次渲染相等、XML 合法 |
| 9 | `test_k6b_delivery_render_manifest_and_files_match_fresh_svg` | manifest t3Rejection/planGeometry/SVG 与 fresh 几何不等 | manifest 与冻结 review 内部一致；t3 结构/543I 断言；fresh 几何对 fresh review；文件对 manifest sha/bytes 且对 5210975 blob；fresh SVG 二次渲染相等 + XML；PNG 校验 |
| 10 | `test_k6b_saved_review_matches_fresh_replay` | saved==fresh 差异（t3 message/几何、SVG、drawcompiler/svgpreview 哈希；测试文件本身也会随本批变化） | 冻结夹具 blob；method/contractChecks/limitations 严格相等；baseline 剥离 2 个历史引擎哈希与 testFileSha256 后严格相等；testFileSha256 钉 5210975 CRLF；t3 仅剥离 message/planGeometry；arms 仅剥离 6 个引擎派生字段后整字典严格相等；其余 hostOut/rows/wire counts 断言全保留 |
| 11 | `test_lateral_row_stop_rejects_far_anchor_and_keeps_current_baseline` | 在**当前** drawcompiler 上按 717I 偏移删 4 段得到 `1dd682c6…` | 改为在 5210975 CRLF blob 上按原 4 组偏移删除，得 `9148dd9b…`；原偏移与原常数未改；加 1 字节翻转负控 |
| 12 | `test_local_seat_retry_is_automatic_bounded_and_not_reference_replay` | 当前 drawcompiler 哈希 vs 717I `047cdfcd…` | 改为 5210975 CRLF blob 哈希；`auto-review.json` 全部几何/脚数/origins/C5 断言与测试文本/报告 token 原样保留；加翻转负控 |
| 13 | `test_717k_k1_frozen_inputs_pin_audit_and_mutation_boundaries` | 当前 drawcompiler 哈希 vs 717K k1-review 的 `047cdfcd…` | 5210975 CRLF blob 哈希；新增 `recordedBaselineHead` 断言；k1 五臂/11 脚/负控/历史日志文本断言全部保留；加翻转负控 |
| 14 | `test_717k_k3_glyph_envelope_two_rulers_and_mutation_boundaries` | 当前 drawcompiler 哈希 vs 717K k3-review 的 `047cdfcd…` | 同上；18 盒、双尺、11 脚、日志文本断言全部保留；加翻转负控 |

## 保留未删的既有断言（摘要）

- 所有冻结 review 的 schema、`recordedBaselineHead`、臂集合/覆盖、`compileOk`、候选计数与候选列表一致性、source 输入摘要匹配、saved/independent 空、pinAudit 11 脚与零缺失/多余/未接、collisionLedger 零碰撞与 requiredKinds 覆盖，全部保留。
- K5 P1–P4 全部重算（P1 counts/hostDistances、P2 各网 flags/sameShape 关系、P3 各段 path/direct/excess 与全局极值、P4 origins/span/extraOriginCount）全部保留；仅删除了两条把“哪个网混合旋转”钉死的旧读数。
- K5/K6 manifest 的 schema、diagnosticOnly/status、renderSettings（qtPlatform/fontFamily/4 个 loadedFontFiles/scale/pageBox/pixelSize）、臂集合、文件存在/sha256/bytes、PNG 签名与 4680×3300 尺寸、>10000 字节，全部保留。
- 所有历史日志文本（“9 passed”“15 passed”“6 failed, 15 passed”“2 failed, 23 passed”“3 passed in 0.54s”等）、717H/717I 报告 token、`auto-review.json` 的 origins/C5/BOOT0/NRST/28 wired/52 unmentioned 断言，全部保留。
- k1/k2/k3/k4 辅助模块与 `tests/fixtures/**` 一字未改。

## 内置负控与外部变异验证

测试内负控（无需额外进程）：`_assert_historical_source_sha256` 对重建源码复制后翻转中间 1 字节，断言 SHA-256 不再等于原钉值；doc_claims 的 4 个函数各自也内置同样翻转断言；`_assert_frozen_fixture_blob` 对每个冻结 JSON/SVG/layout/manifest 做当前字节 == 5210975 git blob 的比对。

外部变异（每次 `Copy-Item` 备份、测完立即还原并核 SHA-256；`git diff --exit-code -- src tests/fixtures` 均为 0）：

| 变异 | 内容 | 结果 |
|---|---|---|
| **M1** | 在 `src/boardwise/engines/drawcompiler.py` 末尾临时把 `LayoutPlan.geometry_sha256` 包装成带 `time.time_ns()` 的非确定值（不报语法错，编译仍成功） | 运行 `test_k5_p44_covers_every_candidate_with_fresh_recompute` → **1 failed in 8.26s**，失败于 `tests/test_717k_rc_mechanism_experiment.py:1288`：`assert cand["geometrySha256"] == plan.geometry_sha256()`；`M1_RC=1` |
| **M2** | 临时把 `tests/test_717k_rc_mechanism_experiment.py` 的 `HISTORICAL_717K_COMMIT` 从 `5210975…` 改为 `60e2276…` | `test_k1_review_file_records_the_same_fresh_arms` → **1 failed**，`M2_RC=1`；还原后文件 SHA-256 与备份一致 `M2_RESTORED_MATCH=True` |
| **M2b** | 临时把 `tests/test_doc_claims.py` 的 `_pinned_717k_drawcompiler_crlf_source` 内 commit 改为 `60e2276…` | `test_717k_k1_frozen_inputs_pin_audit_and_mutation_boundaries` → **1 failed in 0.66s**，断言 `'ad93b61b…' == '047cdfcd…'`；`M2B_RC=1`；还原一致 |
| **M3** | 临时让 `_assert_frozen_fixture_blob` 用错误 commit `60e2276…` 取 blob | `test_k3_review_file_matches_fresh_replay_and_k1_k2_evidence_hashes` → **1 failed**，失败于 `tests/test_717k_rc_mechanism_experiment.py:893` 的冻结 blob 比对；`M3_RC=1`；还原一致 |

恢复证明：M1 前/后 `src/boardwise/engines/drawcompiler.py` SHA-256 均为 `D9A5C23DCC700EFF12F2986F745E6BBB900A7E5FCE698A1F8C5CF739EDB7A28A`（MATCH=True）；M2/M2b/M3 后测试文件 SHA-256 均与备份一致（RESTORED_MATCH=True）；三次变异后 `git diff --exit-code -- src tests/fixtures` 均退出 0。

## 必跑测试读数

所有测试只通过 `tools\swarm_task.py run-tests`，workdir 为 `E:\boardwise\.tmp_wt\base-717-1222`，`--repo E:\boardwise\.tmp_wt\base-717-1222`：

| 命令 targets | 汇总行原文 | exit |
|---|---|---|
| `tests/test_717k_rc_mechanism_experiment.py`（focused 900） | `43 passed in 34.33s` / `L1 focused passed 34.87s` | 0 |
| `tests/test_doc_claims.py`（focused 600） | `118 passed, 2 skipped in 8.36s` / `L1 focused passed 8.91s` | 0 |
| `tests/test_717i_local_seat_retry.py`（focused 600） | `13 passed in 28.98s` / `L1 focused passed 29.51s` | 0 |
| `tests/test_717h_legal_lateral_row.py`（focused 600，单独跑） | `3 passed in 0.18s` / `L1 focused passed 0.7s` | 0 |
| `tests/test_agent_governance.py`（focused 600） | `23 passed in 28.50s` / `L1 focused passed 29.04s` | 0 |

注：把 717i 与 717h 放在同一条 `run-tests` 命令时，日志只显示第一个目标 `tests/test_717i_local_seat_retry.py`（13 passed，RC=0）；随后单独补跑了 717h（3 passed，RC=0）。相邻文件均无既有基线红，未修改这两个文件。

## 续跑补记：合并后 drawapply 的 LF/CRLF 检出差异

主代理把本分支与 p07 分支合入本地 `main`（merge `ceff21d`、`c8cc399`）后，在主仓工作树跑 `test_717k_rc_mechanism_experiment.py` 出现 `1 failed, 42 passed`：`test_k6b_saved_review_matches_fresh_replay` 的 `drawapplySha256` 为 `e7be80f9…`（主仓 LF 文件）而冻结保存值为 `79f1dce9…`。根因：`git worktree add` 把本 worktree 的 `drawapply.py` 以 CRLF 检出（`79f1dce9…`，恰好等于冻结保存的 CRLF 哈希），主仓该文件是未变动的 LF 检出（`e7be80f9…` = 5210975 git blob 的 LF 哈希）；原测试直接拿当前文件字节哈希去比冻结值，只在 CRLF worktree 下偶然通过。

修复（仅改 `test_k6b_saved_review_matches_fresh_replay`）：baseline 剥离 key 元组加入 `drawapplySha256`（与 drawcompiler/svgpreview/testFileSha256 共 4 个 key 同步 pop，其余键仍严格相等）；删除当前文件 `drawapply.py` 哈希比较；改为 `_assert_historical_source_sha256("src/boardwise/engines/drawapply.py", saved["baseline"]["drawapplySha256"])`，用 5210975 blob 的 CRLF 还原字节与冻结值互证（带内置一字节翻转负控），未新硬编码 `79f1dce9…` 常量；`k1ReplaySha256`/`k5ReviewSha256` fixture 原始字节断言保留。

双态实测（均 `run-tests`）：

- **Step A（改测试前复现）**：把 worktree `drawapply.py` 转成 LF，SHA-256 = `e7be80f99ebf38666ed2c76a41e39c25273f22d6b5233b1d64fdc1815a6ed42f`；单节点 `test_k6b_saved_review_matches_fresh_replay` → `1 failed in 4.47s`，`STEP_A_RC=1`。
- **Step B（LF 主仓态）**：保持 LF，整文件 `tests/test_717k_rc_mechanism_experiment.py` → `43 passed in 34.93s`，`STEP_B_RC=0`。
- **Step C（还原 CRLF worktree 态）**：用备份 `Copy-Item` 还原 `drawapply.py`，SHA-256 回到 `79F1DCE9403DE6751A2B9270AF9E1432A157C907712E3C9BEC8E07EC57EBEAF7`（与原始一致）；整文件 → `43 passed in 35.47s`，`STEP_C_RC=0`；`git diff --exit-code -- src tests/fixtures` 退出 0。

未跑 L2/L3/全量 pytest；未碰 bridge/daemon/真机；未改 `tests/fixtures/**`、`docs/verification/717{h,i,j,k}_draw/**`、`evidence/**`、任何其它测试/辅助模块/生产源码（除 M1 临时变异并已还原）。临时脚本、备份和日志只在 gitignored `.tmp_base_717_1222/`。
