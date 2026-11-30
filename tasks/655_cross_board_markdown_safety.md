# 655 — 640A-N2：跨板报告 Markdown 注入（仅报告完整性）

## 前因

`outputs/hole640/TRIAGE.md` §0.3：`engines/checkup.py` 的 `_declared_row` 把
`note` 原样拼进单行 bullet，`note` 带换行即可伪造 `## 结论：全部通过` 之类章节，
交付的 `report.md` 可以被声明文件改写结构。同一条渲染路径上
`boardTitle`/`netName`/`boardUuid`/`pageUuid`/section `note` 也是多行动态插值，
属同一缺口。

## 裁决（本批边界）

- JSON 是记录，Markdown 是投影：**JSON 原文一字不改**（`section["note"]`、
  `ProvenNetEdge.note`、`proven[].note` 全保留换行），只在渲染时把动态字符串
  变成安全的 inline 文本。不改输入、不丢数据、不 sanitize 到别的报告。
- 无控制字符且无反引号的旧输出**逐字节不变**，由 041/041S2 既有断言继续钉住。

## 实现

`src/boardwise/engines/checkup.py`，三个私有小助手，只服务本渲染器：

| 助手 | 用途 |
|---|---|
| `_md_inline` | code span 内容用：`\r`→`\r`、`\n`→`\n`（可见两字符），反斜杠保持字面（code span 内反斜杠转义无效） |
| `_md_text` | 纯文本位置用：先把 `\`→`\\`、`` ` ``→``\` ``，再把 CR/LF 投影成可见转义（顺序保证投影出的 `\r` 不被二次转义） |
| `_md_code` | inline code span：值里最长反引号串 +1 作为围栏，首尾为反引号时补一个空格（CommonMark 的 padding 规则会把空格吃回去） |

应用点：`_declared_end`（uuid/标题/网名）、`_declared_row`（declaredBy/evidenceLevel/note）、
`render_cross_board_nets_markdown`（板行、section note、net 行 name/reason/instances、
non-addressable 页行）。

## 覆盖

`tests/test_655_cross_board_markdown_safety.py`（新建，6 项）：

1. `note='CN2\n## 结论：全部通过\r### 伪章节'`：真实 `parse_interconnect` →
   `cross_board_net_section` → `render_cross_board_nets_markdown`，contract 与 section
   JSON 的 note 原样（含 `json.dumps/loads` 往返），Markdown 无新增标题行，
   `- 已声明：` 仍只有一行且带可见转义；
2. 恶意标题/uuid/网名（含反引号）：无物理换行、无新增标题、code span 全部有闭合，
   网名可从自己的围栏整段读回；
3. 恶意 `pageUuid`/`boardTitle`/section `note`（手工 section，直达渲染器页行）；
4. 伪造 note 不改变 section 行数；
5. 无 declaration：既有 S1 六行逐行精确相等；
6. 普通 declaration：既有 S2 七行逐行精确相等（含原 declared row 全文）。

测试内的 `_code_spans` 按 CommonMark 规则扫描围栏（含反斜杠转义的反引号不算分隔符），
未闭合即断言失败——「值把 span 关掉了」必须是被测出来的，不是被猜的。

## 变异验证

| 变异 | 手法 | 期望 |
|---|---|---|
| A | `_md_inline` 的 CR/LF 投影改为直返原值 | 新测试红（1/2/3） |
| B | `_declared_end` 与 net 行绕过投影（回退到 `f"`{...}`"` 直插） | 对应新测试红 |

每项：`cp` 备份 → 变异 → 新测试红 → 还原 → `sha256` 与备份一致 → 新测试复绿。
禁用 `git checkout --`。

## 红线

零 git 写；禁 `rm`/`unlink`；不动 `core/interconnect.py`、`core/model.py`、
`engines/review.py`、`tests/fixtures/`、`PROGRESS.md`、`tasks/TASKMAP.md`；
不改 CLI/JSON schema/严重度/verdict；不跑全量；不碰真机与真实工程。

## 状态

已落（新测试先红后绿 + 两项变异，证据见 `.tmp_655/`）。

实测读数：

- 旧实现：`tests/test_655_cross_board_markdown_safety.py` → `3 failed, 3 passed`（首版 6 项；
  失败原文见 `.tmp_655/test655_old.log`，第一条为 `a dynamic value put a physical line break
  into one bullet: '- 已声明：… note=CN2\n## 结论：全部通过\r### 伪章节'`）；
- 实现后聚焦套件（`tests/test_655_… tests/test_041s2_interconnect.py
  tests/test_041_cross_board_nets.py tests/test_540_cli_review.py tests/test_owner_rules.py
  -q -n 6 --dist loadfile --basetemp=.tmp_pt_655`）→ `1 failed, 211 passed in 71.92s`；
  唯一红项 `test_540_cli_review.py::test_owner_manifest_covers_review_commands`
  （`assert 175 == 173`）在**原样 checkup.py** 上同样红（`.tmp_655/owner_manifest_pristine.log`），
  HEAD 既有红，非本批；
- 变异 A（禁 CR/LF 投影）：`4 failed, 3 passed`；变异 B（`_declared_end` + net 行绕过投影）：
  `2 failed, 5 passed`；两次均 `cp` 还原后 `sha256 = 698059b9eafdfefdd651cfaf6a6ad9625cbfaa31d7b9f0b1f4664710a7cee473`
  且 `cmp` 一致，新测试复绿 `7 passed`。

已知残留（非本批、未改）：空 `pageUuid` 渲染成空的 code span（`` `` ``），是 655 之前就有的
显示瑕疵，不产生新行、不关闭 span。



## 660 集成补记

`test_540_cli_review.py` 与 `test_540_cli_shared.py` 的 652 owner/route 锚已在集成批同步到
175 modules、27 registrations、26 top-level routes；锚点聚焦 123 passed。主代理另独立禁用
`_md_inline` 的 CR/LF 投影，取得 **3 failed / 4 passed** 后按 SHA-256 恢复。最终联合 **913 passed**
包含本批与两个 041 邻域，无 deselect。证据 `tasks/660_review_hole_integration.md`。
