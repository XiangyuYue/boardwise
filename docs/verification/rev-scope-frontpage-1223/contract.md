# rev-scope-frontpage-1223 交付合同

## 范围

仅报告呈现层：在 `board-report.md` 首屏增加「审查作用域 / 已读与未核板卡」披露与
「可制造性前置问题（首屏速览）」五桶汇总。不改任何规则的 severity / verdict / finding，
不改 `report["conclusion"]` 的任何键与 `oneLiner`（`conclusion` 键集合仍严格为
`CONCLUSION_KEYS` 六键），不改 `report["scope"]`（显式 `--board` 范围，B02B）。

## 新增顶层 JSON 字段 `report["reviewScope"]`

由 `checkup.review_scope_section(report)` 从报告自身确定性汇总，纯数据、无时间戳/随机量；
在 `board_report_section(report)` 开头写入（`_write_checkup_report` 与 `review finalize`
的同一派生路径都会调用），因此 `report.json` 落盘与 finalize 内存重算一致。

| 键 | 含义 |
|---|---|
| `boards` | 每块原理图板 `{boardUuid, title, componentCount, pcbDocuments:[{title,boardUuid}], crossBoard}` |
| `reviewedPcbDocuments` | 已按 `boardUuid` 配对到原理图板的 PCB 文档 |
| `unmatchedPcbDocuments` | 未配对的 PCB 文档（`kind:"pcb"`）与没有 PCB 审查结果的原理图板（`kind:"board"`）；含显式范围下的 `pcbUnlinked` |
| `uncheckedBoards` | 显式 `--board` 范围下未读的板（来自既有 `report["scope"].omitted.boards`）；无则 `[]` |
| `crossBoardUnresolvedCount` | 既有 `source.crossBoardNets.nets` 中 `merged:false` 且 `evidenceLevel:E0` 的组数（未证明同名网组，不复用为已证明边） |
| `scopeNote` | 单板/单 PCB：`本次结论仅覆盖所列板卡；未列出/未匹配的板卡不在本次结论范围内`；多板/多 PCB/有未配对/有未证明跨板组/有未核板：`各板结论仅对本板成立；跨板连接未核对（除已声明外），不得将单板结论外推为整机结论` |

`boards[].crossBoard` 仅当该板出现在 `crossBoardNets.nets[].instances` 或 `proven[]`
的端点上时为 true。

## 首屏 Markdown

`render_board_report` 在 `### 整工程能不能投板：…` 之后、既有 `供电路径` / `front`
与 `### 基线（ERC / DRC）` 之前插入：

- `### 审查作用域与板卡清单`：已读板卡（位号标题、uuid、器件数、PCB 文档、crossBoard）、
  未检查板卡、PCB/原理图未配对项（无则「无」）、跨板同名网未证明组数（E0 / merged:false
  口径）、本次结论作用域 `scopeNote`。
- `### 可制造性前置问题（首屏速览）`：固定五桶，每桶 `N 条` + 最多前 10 行
  （位号 / 板 / 严重度 / 一句原因），超出写「其余见 findings（共 N 条，此处列前 10 条）」；
  五桶全 0 时保留全部桶并写「本次未发现这五类前置问题（不代表未列出项合格）」。
  动态文本统一经 `_md_front_safe`（复用 `_md_text` 的反斜杠/反引号/换行投影，并额外转义
  `& < > [ ]`），不输出活 HTML、Markdown 链接或裸换行。

五桶与当前规则覆盖边界（不伪造规则）：

1. `同位号多符号/重号`：`conn-duplicate-designators` 全部 finding。
2. `原理图有、PCB 无（schematic-only）`：`pcb-footprint-consistency` 按
   `rules/pcb/footprint.py` 真实 message 模板「…在原理图…上有、PCB…上没摆…」或证据
   `no COMPONENT record in PCB …` 分类。
3. `PCB 有、原理图无（PCB-only）`：同规则「在 PCB…上、原理图…上没有…」或
   `is not declared by the schematic board …` 分类。方向判不出的行只进
   `directionUnclear`（「方向待确认」），不计入方向桶。
4. `值不一致`：仅统计真实存在的 `param-value-mpn-match`（板上 value 对 MPN 解码值）。
   当前规则集**没有**专门的「原理图↔PCB 参数值不一致/crossView value mismatch」规则；
   跨视图值对账不在本桶计数内，口径已写在桶内说明。
5. `AddIntoBom/不贴未决`：当前规则集没有独立 BOM/装配标志 rule_id，桶保留并恒为 0，
   写明「0（当前规则未单独判定 AddIntoBom，见说明）」。0 不代表 BOM/装配已核对。

## 兼容矩阵与不变量

- `conclusion`：仍是 `CONCLUSION_KEYS` 六键；`oneLiner` 仍等于 `board_report_verdict` 的
  `line`，也与 `board-report.md` 的「整工程能不能投板」句同源。
- 既有 heading 层级未变：`## 整板报告` → `### 整工程能不能投板` → 新增两个 `###`；
  `### 板：`、`### 基线（ERC / DRC）`、`### 不归属任何板` 计数/顺序不变。
- `report["scope"]` 既有显式板级范围语义未变；新键只读它，不覆盖。
- severity/verdict/规则、parser、cli、reviewfinalize、pcb 等均未改。
- 回退：仅 `src/boardwise/engines/checkup.py` 的新增常量/函数与两处调用，加上新增测试与
  docs；回退时可整段撤销这三处即可（或按 base_sha 重放白名单提交）。

## 反向声明

未核对 ≠ 通过；单板 ≠ 整机；未比对 ≠ 器件缺失；跨板同名网 E0 未证明 ≠ 已连接，
也 ≠ 断开；`AddIntoBom` 桶为 0 ≠ 已核对 BOM 装配；`值不一致` 桶不覆盖尚无规则的
跨视图值对账。

## 实测记录（workdir = 任务 worktree；入口 = `tools/swarm_task.py run-tests`）

- 改动前基线（`tests/test_154_board_report.py tests/test_185_conclusion.py` 一轮）：
  `38 passed in 186.43s`。
- 改动后主入口（`tests/test_154_board_report.py tests/test_185_conclusion.py
  tests/test_rev1223_frontpage_scope.py` + 相邻 5 个只读回归文件，同一 pytest 命令）：
  `314 passed in 183.45s`。其中 314 = 20（test_154）+ 18（test_185）+ 6 + 16 + 7 + 62 +
  108 + 77，逐文件单跑读数见下。
- 改动后 `tests/test_rev1223_frontpage_scope.py`：`6 passed in 0.25s`。
- 改动后 `tests/test_185_conclusion.py`：`18 passed in 117.38s`（改动前未单独留基线读数）。
- `tests/test_025d_checkup_report.py`：`16 passed in 1.66s`。
- `tests/test_655_cross_board_markdown_safety.py`：`7 passed in 0.24s`。
- `tests/test_537d_review_read.py`：`62 passed in 0.89s`。
- `tests/test_537d_finalize_validation.py`：`108 passed in 0.39s`。
- `tests/test_537d_finalize_cli.py`：`77 passed in 3.90s`（finalize 一致性/幂等由该实测覆盖）。
- `tests/test_154_board_report.py` 与 `tests/test_185_conclusion.py` 改动后的读数取自
  上面的 314 合并轮；本次调用确实把全部 8 个 targets 传给了同一条 pytest 命令。
