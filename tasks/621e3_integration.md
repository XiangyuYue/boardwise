# 621E3 — 迁移议题集成全量（验收记录）

- 日期：2026-11-26。
- 上游：`tasks/621_review_rust_migration.md` §4「621E 就绪评估」阻断③。
- 范围：621A/B/C/D1–D7 + 621E1/E2 全部落地后的**一次**集成全量（全量闸：同一议题一次，
  本批新红修复后未复跑全量，用聚焦复验代替；其他线红项不陪跑）。

## 1. 四线实测

| 线 | 命令 | 结果 |
|---|---|---|
| Python 全量 | `.venv/Scripts/python.exe -m pytest tests/ -q -n 6 --dist loadfile --basetemp=.tmp_pt_621e --durations=50 --durations-min=1.0 --junitxml=.tmp_perf_pytest/junit-621e.xml` | **13781 passed / 21 failed / 27 skipped / 2 xfailed in 2408.47s（40:08）** |
| connector | `cd connector && npm test && npm run typecheck` | **926 passed / 0 failed**，tsc 零告警 |
| DSH | `cd dsh-plugin && npm run typecheck && npm test && npm run build` | **218 passed / 1 skipped**，typecheck/build 过 |
| Rust | `cd rust && cargo fmt --check && cargo clippy -- -D warnings && cargo test` | **392 passed / 0 failed**，fmt/clippy 零告警 |

JUnit：`.tmp_perf_pytest/junit-621e.xml`；durations 前 50 已随日志留存（最慢 88.06s，
draw 侧用例占多数，供后续性能议题使用，本批不优化）。

## 2. 21 条红的归属与处置

**本线锚点失更 4 条（已重钉，聚焦复验 41 passed）**：

- `test_126a_pcb_review_plumbing::test_the_rulebody_digest_covers_the_pcb_subpackage`：
  621D7/E2 改了 `rules/pcb/ipc.py` 与 `rules/reviewmath.py`，按审计惯例追加批次记录，
  direct `fec20a81 → da4b807b`、recursive `85290a3a → 167a892f`（指纹算法未改，
  未重生成 621A golden）。
- `test_540_cli_draw/shared/review::test_owner_manifest_covers_*`（3 条）：模块计数钉
  165 → **173**，8 个新增模块全部来自迁移批（621B/D1/D2/D3/D4/D6/D7），已补审计注释。
  此三类锚点此前未进任何聚焦集，失更是多批累积，本批一并修正。

**其他线红项 17 条（按 owner 披露，不陪跑、不隐藏）**：

- `test_540c_contracts` ×4：既有 CLI help/argparse 漂移（此前多批已披露，owner=CLI/shared）。
- `test_620a_replay_engine_current` ×2：绘制线引擎 hash 与 `evidence/548P126` 记录漂移。
- `test_548c4` ×2 / `test_548c5` ×1 / `test_548c6` ×3 / `test_548j` ×1 /
  `test_543e` ×1 / `test_543f2` ×1 / `test_543h3b` ×1：绘制线 golden/行为钉。
- `test_133c_foc_ground` ×1：`core.values` 开始认 `0R`，该钉 pin 旧拒读行为；
  shared values 解析器被其他线改动，非本批。

修复后**未复跑全量**（全量闸：本批新红已定位修复，聚焦复验 41 passed 覆盖 4 个重钉
文件全部用例；其余 17 条无新证据不陪跑）。

## 3. 结论

阻断③（集成全量未做）**已消除**：一次完整四线集成有实测、有 JUnit、红项逐条有归属。
迁移线自身锚点全绿；发布闸不因本记录而降级——其他线 17 条红项在发布前须由其 owner
处置或书面披露，本记录不等于「全绿可发布」。

默认仍 `BOARDWISE_RUST_REVIEW=off`；auto 已开放非默认；无 git 写/发布/打包新版本。
