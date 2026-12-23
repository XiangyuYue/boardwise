# D1 验收报告：`eprj3gen` 离线后处理与 Gate 1 自审模块

批号：`d1-eprj3gen-1223`；分支：`task/d1-eprj3gen-1223`；基线 `774df9879b284ec9a98aeaaf2d5e97fe765c59b3`。全部改动仅落在 allowed 四类：新建 `src/boardwise/engines/eprj3gen.py` 与 `tests/test_eprj3gen.py`，在 `contracts/module-owners.json` 注册 `"engines/eprj3gen.py": "draw"`，新建本目录 `API.md` / `REPORT.md` / `ASSET-ROW.md`。未改 `cli.py`、`commands/**`、其它源码/测试/夹具/热文件/`docs/draw-agent-assets.md`。

## 交付内容

- `boardwise.engines.eprj3gen`（owner `draw`，import 仅标准库 + `core.geometry`/`core.pageframe`/`core.textmetrics`/`parsers.epru_stream`/`parsers.schematic`，无 review/cli/assembly 导入，无全局可变状态，纯函数深拷贝输入）。
- 公开 API 与版本化 schema（详见 [API.md](API.md)）：
  - `sync_flag_name_attr` → `boardwise.eprj3FlagSync/1`
  - `audit_grid5` / `snap_to_grid5` → `boardwise.eprj3Grid5Audit/1`
  - `ensure_flag_library_blocks` → `boardwise.eprj3FlagLibrary/1`
  - `plan_label_placement` / `conservative_text_box` → `boardwise.eprj3LabelPlan/1`
  - `audit_esch2_page` → `boardwise.eprj3Gate1Audit/1`
- 复用而非另造：记录流解析复用 `parsers.epru_stream`（`iter_epru_records`/`resolve_records`）与 `parsers.schematic` 的 `_iter_schematic_records`/`_split_page`/`_collect_symbols`/`_symbol_details_from_records`/`_net_markers`/`_unit_of`/`_sheet_declarations`；图幅/标题栏复用 `core.pageframe`（`page_box_from_sheet_attrs`、`title_block_from_sheet_attrs`）；文字宽度/行高复用 `core.textmetrics`（`render_width`、`advance`、`TEXT_ROW_HEIGHT`、`FLAG_NAME_ROW`）；位姿变换复用 `core.geometry.transform_point`。无新正则记录解析器、无第二套宽度模型、无第二套布局器。
- 所有测试用内存合成最小 `.esch2` 文本/记录字典，经 `_page`/`_record` 构造，不读任何真实工程或 ignored 文件，不写仓库根临时文件（仅 pytest `tmp_path`/内存）。

## 实测读数（run-tests 唯一入口）

1. `tests/test_eprj3gen.py`（L0 quick，19 用例，覆盖旗名同步/覆盖与跳过、5 网格审计与 snap、库块补齐/缺失/冲突/输入不原地改、标签默认与受阻阶梯/page 模式/显式 offset-align-candidates、Gate 1 图幅不默认 A4、标题栏禁地/不支持姿态、越界、旗名 null/stale/missing、文字框重叠/压非所属线/压本体/压位号、off-grid、期望网表 missing/extra 脚、一脚两网、NC 接多脚网、未提及≠显式 NC、记录输入与原文本不变）：

~~~
[quick-4d1235b7cc] tests/test_eprj3gen.py: 19 passed in 0.27s
L0 quick passed  0.91s
# 文档落盘后复跑 [quick-5956e7158e]：19 passed in 0.22s；L0 quick passed  0.96s
~~~

2. `tests/test_owner_rules.py`（L1 focused）：

~~~
15 passed, 1 failed in 10.05s
FAILED tests/test_owner_rules.py::test_the_scan_sees_the_package
AssertionError: found 201 modules, expected the 200 this batch owns — a new module needs an owner line in contracts/module-owners.json
~~~

  说明：本批新增一个生产模块使扫描数由 200 变 201；`contracts/module-owners.json` 已注册且 `test_every_module_has_exactly_one_owner` 等 15 项通过。唯一红项是 `tests/test_owner_rules.py` 第 284 行硬编码字面量 `200`，该测试文件不在本任务 allowed（WORKER-RULES 第 3 节：治理元测试严禁修改），故本批未触碰；需 Integrator 在集成时把期望计数改为 `201`（并复核其它并行批新增模块）后复跑 `tests/test_owner_rules.py`。这是唯一 skip 的已知绿缺口，不是模块 owner/导入方向问题。

3. `tests/test_doc_claims.py`（L1 focused，只读核验；本批新增文档后复跑与基线一致）：基线

~~~
118 passed, 2 skipped in 9.07s
L1 focused passed  9.79s
~~~

  新增本批文档后复跑：`118 passed, 2 skipped in 4.13s`（`L1 focused passed  4.82s`）。

  本批未改 `docs/draw-agent-assets.md`、SKILL 副本或任何其引用的热文件；[ASSET-ROW.md](ASSET-ROW.md) 为待 Integrator 粘贴草稿。

## 变异验证（cp 备份到 `.tmp_d1/mut/eprj3gen.orig.py` + SHA-256 还原；未用 git restore）

原文件/备份 SHA-256：`D62DA5E2254A4B015E036F6EF4CFE05B0CA15D2A103F68BD3180AEA56B38DE6D`。每组变异仅改生产 `src/boardwise/engines/eprj3gen.py`，跑 `run-tests --mode quick tests/test_eprj3gen.py`，随后 `Copy-Item` 备份还原并核对 `Get-FileHash -Algorithm SHA256` 与原值逐字一致，再跑同一命令复绿。

| # | 变异点（生产因果 hunk） | 变异后原始读数 | 先红用例 | 还原 SHA-256 | 恢复后读数 |
|---|---|---|---|---|---|
| M1 | `sync_flag_name_attr` 删掉写回 `body["x"]/["y"]/["align"]` 三行（只留 touched 记录） | `3 failed, 16 passed in 0.29s` | sync GND/Power、sync records 输入、audit sync-clears | `D62DA5E2…B38DE6D` 一致 | `19 passed in 0.20s` |
| M2 | `audit_esch2_page` 把 `issues.extend(_grid_issues(view))` 短路为 `pass`（跳过 Gate 1 的 5 网格审计） | `1 failed, 18 passed in 0.26s` | `test_audit_off_grid_issue_is_independent_and_snap_clears` | `D62DA5E2…B38DE6D` 一致 | `19 passed in 0.20s` |
| M3 | `_connectivity_audit` 把 pin-on-multiple-nets 发射循环改为 `for pin_ref in []` | `1 failed, 18 passed in 0.26s` | `test_audit_pin_on_two_business_nets_and_net_name_conflict` | `D62DA5E2…B38DE6D` 一致 | `19 passed in 0.23s` |
| M4 | `_connectivity_audit` 把 `if expected_nc_checked:` 改为 `if False and expected_nc_checked:`（短路 NC 接多脚网/缺标记检查） | `1 failed, 18 passed in 0.28s` | `test_audit_nc_pin_connected_and_unmentioned_vs_explicit_nc` | `D62DA5E2…B38DE6D` 一致 | `19 passed in 0.23s` |

**变异下仍绿断言解释**：M1 下 16 条非 sync 写回用例仍绿（grid 审计/snap、库块补齐、标签定位、不依赖 sync 的几何/连通用例），它们不经过旗 `Name` 写回；M2 下独立 `audit_grid5`/`snap_to_grid5` 用例、其余 Gate 1 用例仍绿，因变异只短路 `audit_esch2_page` 内对共享 `_grid_issues` 的调用，未改共享审计实现；M3 下 `net-name-conflict` 断言与 NC/其他用例仍绿，因只删 pin-on-multiple 发射循环，簇多网名与 pin 双网归属字典仍在；M4 下显式/未提及计数断言与 internal 用例仍绿，因只短路 `expected_nc_checked` 块，期望网表比较、显式 NC 列表与 unmentioned 计算独立保留。4 组变异均在恢复后复绿且源 SHA 与原文件/备份一致。

## 明确未做项 / 集成交接

- 未接 CLI：未改 `src/boardwise/cli.py`、`src/boardwise/commands/draw.py`；子命令名/参数与需走集成锁的说明见 [API.md](API.md) 末节。
- 未跑官方 `lceda-pro format validate`、未做原生宿主三关（Gate 2 Protel2 逐脚回读、Gate 3 原生 PNG 视觉、宿主 DRC）；本模块只覆盖 Gate 1 离线自审。官方 `format validate` 的跨工程 `META` `REF_UNVERIFIABLE` info 边界写入 [API.md](API.md)，本模块不冒充执行官方 validate。本批无任何真机/bridge/daemon 调用。
- 未读写 `E:\LC Project` 或任何工程容器：实现与测试只用代码内合成记录流；未拷贝真实工程文件/片段入库。
- 资产表行待 Integrator 粘贴：[ASSET-ROW.md](ASSET-ROW.md)；`docs/draw-agent-assets.md` 与 `tests/test_doc_claims.py` 未改，由 Integrator 统一维护。
- 已知后续由 Integrator 收口：`tests/test_owner_rules.py` 模块计数 200→201 的机械字面量更新（不在 worker allowed）；并行批合并后按总模块数复核。
- 参考工程实测发现（只读）：本地三页参考工程的 `_sheet_declarations` 被既有 parser 判 `multiple`（同页多个无位号符号），故 `audit_esch2_page` 对该页需要调用方传已测 `sheet_attrs` 才能避免 `page-size-unreadable`；这是复用既有 `_sheet_declarations` 的真实限制，未改 shared parser，留后续集成评估。
