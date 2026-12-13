# B02D — 离线 board scope 合同的负例覆盖收尾

状态：**主代理最终集成验收通过（2026-12-13）**。合同权威：[`large_project_b01_scope_contract.md`](large_project_b01_scope_contract.md) §C3/§C5/§C6。

## ① 前因后果

B01 §C6 要求完整负例。B02B 落地 `checkup --file ... --board UUID` 的显式范围后，B02C 修好并验收了 re-gate 持久化，但主代理读代码发现一处真缺陷并列出五类未覆盖负例：

- **缺陷**：`_explicit_board_scope` 的 `owned` 集合由**每块板**（含空 uuid 板）的 `page_uuids` 组成。parser 把悬空页折进一块 uuid 为空的 `unattached` 组（`parsers/schematic.py:401-408`，仅 ≥2 板时生成），于是该组被当成「已有归属」：真正无归属的页永远进不了 `omitted.unownedPages`，而 `omitted.boards` 里多出一块 `uuid: ""` 的「板」，`verdictWhy` 的「未审板 N 块」也被抬高一块。
- **缺的负例**：真实 parser 下的无归属页、CLI 级 `ambiguous-board-uuid`、CLI 级 `--interconnect` 越界不求值、NC/unproven 在显式范围下不被降级、`report.md` 的范围结论（含 re-gate 重写后）。

## ② 当前树状态

HEAD `d97ba0d735192a29ae1577bf1420ca8605709a41`，工作树**混合未提交**（B02B/B02C 及他人 hunk 均在树上）。

| 文件 | 交付前 SHA-256 | 交付后 SHA-256 | 备份 |
|---|---|---|---|
| `src/boardwise/cli.py` | `075EB8AF…B7011803` | `114411F9…25F65BFBD` | `.tmp_large_project/b02d/backup/cli.py`（= 交付前逐字） |
| `tests/test_large_project_board_scope.py` | `9E99934D…291E9ED5` | `94CE92BD…854A9C5F` | `.tmp_large_project/b02d/backup/…`（同上） |
| `src/boardwise/core/netlist.py` | `7A003BA4…4A133DB` | 未动 | — |

本批因果项只有 `cli.py` 两处（`_explicit_board_scope` 的 `owned` 与 `omitted_boards`），其余 diff 是 B02B/B02C 既有未提交内容。

## ③ 文件域与禁触

允许并实际改动的文件：`src/boardwise/cli.py`、`tests/test_large_project_board_scope.py`；新建 `tasks/large_project_b02d_scope_coverage.md`、`evidence/large-project-b02d/REPORT.md`。

未触碰：`core/`（含 `netlist.py`）、`engines/`、`commands/`、其他 tests、`tests/fixtures/`、`contracts/`、`dsh-plugin/`、`connector/`、既有任务文档、任何真实工程。未跑 daemon、未做 git 写、未删除文件、未跑全量。

## ④ 交付物与验收（实测）

1. **无归属页**：`owned` 只计非空 BOARD uuid 的 `page_uuids`；空 uuid 组不作为 `omitted.boards` 的一块板。新用例 `test_a_real_orphan_page_is_disclosed_and_never_counted_as_a_board` 走 `_stream(orphan_page=True, pcbs=())` → 真实 parser + 真实 CLI：`unownedPages == [{"pageUuid": "page-3", "title": "Page 3"}]`、`omitted.boards` 只有 `board-b`、`covered` 不含 `page-3`、report 模型无 page-3、report.md 含「无归属页 1 个」。
2. **`ambiguous-board-uuid`**：`test_two_boards_with_one_uuid_are_refused_by_name_before_any_report`，monkeypatch `_load_model` 返回两个同 uuid `BoardModel`（避免 parser 先拒），断言 exit 2、stderr 含 `ambiguous-board-uuid` 与 `2 boards carry uuid`、无 `report.json`，并断言模型读取**确实发生过**（拒因来自 resolver）。既有五种 kind 的 helper 测试未改。
3. **CLI interconnect**：真实 JSON 声明文件 + 真实 `load_interconnect`，`_load_model` 换成带 `MOTA` 网的两板模型以隔离容器写法。仅选 A：`declared=1 / evaluated=0 / notEvaluated=1 / provenCount=0 / proven=[]`，`scope.omitted.crossBoardNets == [{"index": 0, "reason": "board-not-selected"}]`，`count=0`；选 A+B：`1/1/0`，`provenCount=1`、`proven[0].merged=false`，同名网仍是 `E0 / welded-by-name / merged=false`。
4. **unproven / NC**：`reviewsets/injected/nc-pin-grounded.epro2`（BOARD `545d73493d913ad1`）显式选择后仍 **exit 1**、`conn-nc-and-must-connect` 仍 ERROR、`summary.exitCode=1`、verdict 仍 `incomplete` 且含「1 项 ERROR」。同名网不焊接：单板范围内该通道**不存在**（不产生零值占位），双板范围下 `merged=false` 且无 `provenCount`。规则未改。
5. **markdown**：实际 `report.md` 含 `**显式板级范围（所选范围，非整工程）**` 与 `` `scope.complete` 只说明请求单元读取完整 ``；`_apply_warning_triage` 后重新 `render_report_markdown` 两次，两条文字与 `summary.conclusion` 仍在。

## ⑤ 纪律与红线

未删宽断言、未 skip/xfail、未调参凑过、未改 B02C 持久化语义、未新增选择器/规则/模型。变异恢复用 `cp` + `sha256` 核对（不用 `git restore`）。真实工程未读，文档匿名。旧实现验证同样是 `cp` 备份回放后逐字恢复。

## ⑥ 预算与交卷

- 聚焦测试：`pytest tests/test_large_project_board_scope.py tests/test_checkup_cli.py tests/test_025d_checkup_report.py tests/test_041_cross_board_nets.py tests/test_041s2_interconnect.py -q -n 6 --dist loadfile --basetemp=.tmp_pt_b02d_coverage` → **282 passed**。
- 旧实现（`075EB8AF…`）跑新负例 → **1 failed, 6 passed**（只有无归属页那条红，其余六条是既有行为的补证）。
- 变异两处均先红、`cp` 恢复后 SHA 与改后逐字一致（`114411F9…`）。
- **未覆盖**：真实 14 板工程、CBB、live/daemon 路径一律未跑，不得据此宣称已覆盖；规则级「unproven 网 → UNKNOWN」本批只用 E0 通道与既有 unproven 测试作证，未新增 UNKNOWN 断言。
