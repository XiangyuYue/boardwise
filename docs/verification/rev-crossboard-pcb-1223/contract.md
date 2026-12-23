# rev-crossboard-pcb-1223 — 行为合同

范围：`src/boardwise/engines/pcbreview.py`、`src/boardwise/rules/pcb/footprint.py`、
`tests/test_rev1223_pcb_scope.py`。不改 `cli.py` / `rules/pcb/base.py` / 解析器 / fixtures。

## 改动

- `pcbreview.py:1656 pcb_resume_key(board_uuid, title, disambiguator=None)`：两参调用与基线逐字节相同；
  给 `disambiguator` 才追加 `::pcb:<suffix>`。
- `pcbreview.py:1681 pcb_resume_keys(units)`：纯函数；按 `board_uuid` 计数，仅当同一 uuid 出现 ≥2 份
  PCB（含空 title 不参与 uuid 分支）时，按单元顺序给每个单元 `0,1,…` 后缀；同 title 也不撞；其余单元 key 不变。
- `pcbreview.py:1935 run_pcb_review`：可选单元第 5 位为该 PCB 的显式位号子集（`None`=未给）。4 元组旧调用
  不变。过滤 `board_uuid` 前先统计整份单元表的重复 uuid 与文档标题列表；过滤后保持同一 key/scope。
- `pcbreview.py:2196-2214`：给 context 动态挂 `schematic_designator_scope`（frozenset 或 None）与
  `footprint_scope = {status, boardUuid, pcbDocuments, checked}`（仅在同 board ≥2 份 PCB 时）。
- `pcbreview.py:1368/1448 _board_entry`：仅在存在 `footprint_scope` 时追加加法字段 `footprintScope`；
  `status ∈ {"ambiguous-partition","explicit-partition"}`，`checked` 布尔；单 PCB 不带此键。
- `pcbreview.py:2300`：旧的两参裸 uuid checkpoint key 视为已知 legacy key，不报 leftover；同 uuid 多 PCB 时
  不拿 legacy checkpoint 复用（避免把一份 PCB 的结果回放到另一份），该单元重新审。单 PCB resume 不变。
- `footprint.py:231 _ambiguous_partition_without_mapping`：唯一守卫（M1 目标）。
- `footprint.py:668-700 check`：`ambiguous-partition` 且无显式子集时只对同板同名封装几何做纯 PCB 检查，
  然后追加一条 INFO 披露并返回；不做整板缺失/未声明/逐件对账，不产生 ERROR/WARN。文案含「同一 board
  关联 N 份 PCB（标题列表）」「本批无器件分区映射，跨 PCB 归属未知，未做器件缺失判定（不等于检查通过/
  无差异）」「请勿据此判未摆/补摆」。`rule_id` 仍是 `pcb-footprint-consistency`（下游 findings/severity 消费不变）。
- `footprint.py:710-716`：显式子集时 `scope_refs = sch_refs & scope`，`missing = scope_refs - pcb_refs`；
  `declares_not_for_pcb` 豁免继续生效；未声明反向检查与逐件对账维持原逻辑；`_summary` 证据追加显式分区说明。

## 行为合同矩阵

| 情形 | 缺失判定 | 结果披露 | resume key |
|---|---|---|---|
| 单 PCB（显式 `units` 或 1 份文档） | 与基线相同：整板 `sch_refs - pcb_refs`，`Convert to PCB=False` 豁免 | 无 `footprintScope`；原 summary INFO | `pcb_resume_key(uuid,title)` 原样 |
| 独立双 BOARD 各 1 PCB（uuid 不同） | 各自只对自己的 `BoardModel` 对账，基线不变 | 无 `footprintScope`（每 uuid 计数=1） | `board-a`、`board-b` 原样 |
| 同 BOARD 多 PCB（≥2 份），无映射 | 不做缺失/未声明/逐件对账 | `footprintScope.status="ambiguous-partition"`, `checked=false`；1 条 INFO 范围说明 | 每个单元 `uuid::pcb:0/1`，稳定且互异；legacy key 不复用 |
| 同 BOARD 多 PCB + 显式分区（单元第 5 位） | 仅在子集内 `sch_refs ∩ scope - pcb_refs`；豁免照旧 | `footprintScope.status="explicit-partition"`, `checked=true`；按既有规则出 finding/summary | 同上（消歧针对 uuid 重复而非是否给 scope） |

## 调用方与兼容

- `run_pcb_review` 离线 `checkup` 与在线 `checkup` 共用同一 runner（在线只是把归档写到临时文件），逻辑一致；
  本批未连编辑器/真机，在线路径未单独实测。
- `review_units()` 仍返回 4 元组；可选第 5 位是调用方内存传入的 `units`，不改公开 shape。
- `tests/_pcb_cache.py` 的缓存包装器只在列出的 kwargs 上转发；本批不改它，故显式分区走 `units` 第 5 位，
  避免传新关键字被 `TypeError`。测试中 `units is not None` 会旁路缓存。
- `pcb_resume_key` 外部调用：`cli.py:9974-9990`（resume 索引拼接）、`cli.py:11610-11678`（partial 前缀）、
  `tests/test_large_project_resume.py:732`。两参行为不变。`cli.py` 自己写 partial 仍按两参 key，同 uuid 两份 PCB
  在 CLI 的 partial 账本里仍会撞 key；引擎不会误用 legacy checkpoint（安全重审），但 CLI 侧彻底唯一需后续改
  `cli.py`（本批白名单外，未改）。

## Negative controls / 不做宣称

- 未比对 ≠ 通过：`checked=false` 与 INFO 文案显式声明「未做器件缺失判定（不等于检查通过/无差异）」；单板级
  `footprintScope` 不冒充 complete/pass。板条目原本没有 verdict 枚举；报告级 `completion` verdict（
  `cli.py` `pcbReviewMissing` 等）不在本批文件域，未改，因此默认 checkup 的「通过/不通过」总判定未纳入本披露。
- 不伪造跨板缺失：无映射时不产生任何「没摆/缺失」ERROR/WARN，不猜测分区。
- 不宣称重复 PCB 不双审、分歧库不串板、`ambiguous-pcb-link` exit 2、默认 CLI 拒审有变化；这些仍待
  `cli.py`/`checkup` 批次处理。
- 显式分区是调用方给出的归属；给错分区仍会按错分区判定（合同边界）。

## 回退

两生产文件为纯增量：去掉 `footprintScope` 分支与也算加法；回退可用本批 `.tmp_mut/*.bak`（基线快照，不进 commit）
或 revert 本批 commit。注意不要用基线备份覆盖成品（`.tmp_mut/*.fixed.bak` 为修复后快照）。

## 基线/测试读数

- 基线（改动前）`run-tests --mode focused tests/test_151_footprint_consistency.py tests/test_151b_footprint_id_fallback.py`：
  `38 passed in 16.35s`。
- 改动前新测试：`6 failed in 0.30s`（含 `assert {'R1','R2'} == {'R1'}` 与 `unexpected keyword argument` 之前的
  5 个行为失败）。
- 修复后三文件：`44 passed in 15.60s`、恢复后 `44 passed in 15.71s`、最终 `44 passed in 15.55s`。
- 相邻回归：`test_126d_pcb_verdict_gate.py` `54 passed in 26.23s`；
  `test_038t_footprint_declared.py` + `test_large_project_resume.py` `36 passed in 2.16s`。
