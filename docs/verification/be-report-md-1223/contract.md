# be-report-md-1223 合同：板外端点人读披露与 resume 实时补算

## 1. `run_pcb_review` 的 resume 口径（`pcbreview.py`）

- 抽出一个模块内私有辅助函数 `_offline_board_endpoints_summary(board: Any) -> dict`，
  把原新审分支里的端点统计（`endpoints_from_geometry_pads` + `summarize_board_endpoints`）
  原样收进去；新审与 resume 两个分支调用同一个函数，避免两把尺子漂移。
- resume 复用分支在 `board = read_board()`、`copy.deepcopy(entry)` 之后，把
  `resumed_entry["boardEndpoints"]` 赋值为 `_offline_board_endpoints_summary(board)`
  的实时结果，再放入 `boards`。旧 checkpoint 里已有的 `boardEndpoints`（空、旧口径或任意
  冻结值）都会被当前真实计算值覆盖。
- 冻结 checkpoint 不被写入：收到 `resume_entries` 后只对 `copy.deepcopy(entry)` 的副本
  赋值；`resume_entries` / 原始 `entry` 在调用前后逐键相等（测试用 deepcopy 快照断言）。
- `entry` 的 `findings`、`checksRun`、`crossView` 及其余既有键不做改动；不新增 Finding，
  `rules_errored` 仍只来自 checkpoint 的 `ruleErrors` 与新跑单元的坏规则。展示键变化
  不进入规则输入、不改变返回 findings 或 `checksRun`。
- 该键只是展示值：不改变任何判定字段，也不参与规则。

## 2. `board-report.md` / `report.md` 的 Markdown 披露（`checkup.py`）

- 两个产物的关系：`render_board_report(report)` 是唯一的整板报告渲染器。
  `board-report.md` 由 CLI 直接调用它写出；`report.md` 由 `render_report_markdown`
  在「整板报告（board-report）」段落里以 `with_parts=False` 调用同一个函数。
  因而把新小节放进 `render_board_report`，两份产物同时获得同一份披露。
- 新增公开常量 `BOARD_ENDPOINTS_HEADING = "板外端点与安装焊盘披露（附加视图）"` 与
  `BOARD_ENDPOINTS_NOTE`，新增 `_render_board_endpoints_section(report: dict) -> str`。
- 插入位置：`render_board_report` 在逐板/未归属 finding 段落之后、器件账本
  （`if with_parts:`）之前追加新小节。它是后部附加小节，不改首屏固定标题列表与顺序
  （`审查作用域与板卡清单`、`可制造性前置问题（首屏速览）`）、结论行、`oneLiner`、
  既有板卡分组与基线段落。
- 输出条件：至少一个 `pcb_review.boards[]` 项带 dict 型 `boardEndpoints`，且
  `totalEndpoints > 0`，或 `byNet[]` 中存在
  `requiresExternalCircuitEvidence is True` 的行。没有任何端点读数、键为 `None`、
  或所有板 `totalEndpoints == 0` 且无上述行时，函数返回空字符串、不追加任何行，
  报告 Markdown 与改动前逐字节一致。
- 小节内容（只陈述事实）：逐板标题与（有则写）`boardUuid`、`totalEndpoints`、
  关键计数（`platedHoleEndpointCount` / `bareMechanicalHoleCount` /
  `noNetEndpointCount`）；`requiresExternalCircuitEvidence is True` 的 `byNet` 行
  给出网络名、`endpointCount` 与 `statusText` 原文（`板外端点，需外部电路证据`）。
  若该板 `byNet` 非空、全部 `hasComponentPins is True` 且 `noNetEndpointCount == 0`，
  附一句「这些端点所在网络均有器件引脚（仍为附加披露，不替代连通审查）」。
  小节末尾固定带边界说明
  「本节为板外端点附加披露，不改变本报告结论、封装对账状态或网络连通判定。」
- 所有报告动态字符串（标题、boardUuid、网络名、statusText）经既有
  `_md_front_safe` 投影；不新增 verdict/结论字段，不改 Finding。

## 3. 测试（`tests/test_be_report_md_1223.py`，新建）

1. `test_markdown_shows_endpoint_disclosure_without_changing_front_page`：
   合成报告含一条 `MECH_ONLY`（`requiresExternalCircuitEvidence=True`）行、一条已连
   器件引脚行和一个 `totalEndpoints=0` 对照板。断言标题、`MECH_ONLY`、
   `板外端点，需外部电路证据`、计数、boardUuid、边界句出现；对照板不出现；首屏固定
   标题顺序与未加该节时一致（去掉新标题后，`##`/`###` 标题序列完全相同）；summary /
   completion 快照不变；`report.md` 与 `render_board_report` 两份产物都出现该节。
2. `test_zero_endpoint_reports_render_byte_for_byte_identically`：
   同一报告在「不带 `boardEndpoints`」「带 `totalEndpoints=0` 的读数」
   「`boardEndpoints=None`」三种输入下调用 `render_report_markdown`，输出字符串
   逐字节相等；`render_board_report` 同样相等；且不出现新标题。
3. `test_run_pcb_review_resume_recomputes_endpoints_without_mutating_checkpoint`：
   两个合成单元跑首轮并用 `on_entry` 收 entry，构造旧值 `boardEndpoints` 的 checkpoint；
   第二轮带 `resume_entries` 只复用第一个单元。断言复用 entry 的 `boardEndpoints`
   等于实时 `_offline_board_endpoints_summary(board_one)`，且覆盖了旧值；输入 checkpoint
   深拷贝前后相等、旧值仍保留；其余 entry 键、`checksRun`、返回 findings（序列化）与
   `rules_errored` 与禁用补算的基线（monkeypatch 仅把展示计算换成哨兵值）一致。

## 4. 实跑回归（命令与汇总）

均使用 worktree 的 `tools/swarm_task.py run-tests --mode focused <单文件>`，由入口
从当前 `.boardwise-task.json` 读取任务并设置 worktree `PYTHONPATH`：

- `tests/test_be_report_md_1223.py` → 3 passed in 0.13s
- `tests/test_board_endpoints_report_1223.py` → 5 passed in 0.37s
- `tests/test_rev1223_pcb_scope.py` → 6 passed in 0.15s
- `tests/test_025d_checkup_report.py` → 16 passed in 6.17s
- `tests/test_rev1223_frontpage_scope.py` → 6 passed in 0.21s
- `tests/test_154_board_report.py` → 20 passed in 51.83s
- `tests/test_189b_mid_pack.py` → 19 passed in 0.44s
- `tests/test_058_needs_datasheet.py` → 12 passed in 2.63s
- `tests/test_200a_report_integration.py` → 1 failed, 11 passed in 0.55s；失败用例
  `test_json_keeps_the_three_arrays_and_gains_no_part_list` 断言 `board_report_section`
  键集合时多出 `frontPage`/`questions`。这两个键在基线 `HEAD:src/boardwise/engines/checkup.py`
  已存在（构建返回值的 7416/7431 行），本批未触碰该函数，属基线/他批失败，未修改
  既有断言。其余 11 条通过。

未覆盖项：未跑全量/L2/L3（任务仅允许 L0/L1，且明确禁止全量）；未做真机/bridge。
风险：`_render_board_endpoints_section` 只读 `pcb_review.boards[]` 的 `boardEndpoints`
字典；手工构造、缺少该键或不符合该形状的报告一律不输出，保持旧行为。
