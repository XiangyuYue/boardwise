# 700AJ — 真实图幅证据贯穿 compile / plan / apply

状态：完成（离线聚焦验收）；未真机、未发布。本批只做图幅硬闸，不做岛间分区、多器件拖动或真机落图。

## 1. 前因与完成条件

700AI 已提供只读 `boardwise draw preflight`，能从目标页自己的
`sys.get_document_source` 读取 `Width/Height`、标题栏属性并给出 `pageBox`。但调用链仍有三个洞：

1. `draw compile` 只能消费手工 `--page-box`，不能直接消费 preflight 证据；
2. 页级 `draw plan --page` 没有重读真实图幅，A3 saved page 可以先变成 A4 目标页的计划；
3. `draw apply` 在真实图幅读不到时仍可能以手工 `--page-box` 代替真实页。

用户裁决：**编译前必须确认真实 EDA 图页大小，绝不能把按 A3 绘制的图贴到 A4 上。**

完成条件：

- `draw compile --preflight <报告>` 消费版本化 preflight 的 pageBox / sheetAttrs；
- live `draw plan` 在编译或建立 ChangePlan 前重新读取目标页，拒绝图幅不匹配；
- `draw apply` 的真实图幅 unreadable 时，手工 `--page-box` 不能放行，必须零写拒绝；
- 纯离线诊断 compile/plan 仍可使用显式 `--page-box`，不连接编辑器，也不因此获得 live 落图资格。

## 2. 基线与混合树归属

- HEAD：`4fc3eeb2cb28a5b5474e197d5645c2ffa2106da6`，branch `main`，混合未提交工作树。
- 基线聚焦测试：`78 passed in 42.90s`。
- `src/boardwise/cli.py` 含 700AI 与更早绘制批改动；动手前 SHA-256：
  `10D764805BC064083DD62BBA4EC2C3E3BFC0DD6CBEC8C5CE61D9658C96DD8339`。
- `src/boardwise/commands/draw.py` 动手前 SHA-256：
  `F620F22296521A66FA7C83766A3EC436DB3C915FFB2C884400B9EAA9088AC7CC`。
- 主代理备份：`.tmp_700aj/backups/`；恢复只允许 `cp`/Copy-Item + SHA-256，禁止 git 恢复。

## 3. 文件域与复用边界

实现文件域：

- `src/boardwise/cli.py` 的既有 draw compile/plan/apply 图幅段；
- `src/boardwise/commands/draw.py` 的 `--preflight` 参数与 apply 图幅说明；
- 新 `tests/test_700aj_page_size_chain.py`；
- 本任务书、`docs/draw.md`、`docs/draw-agent-assets.md`、对应 doc-claims 与证据。

复用 `_draw_live_page_box`、`pageframe`、`PageCompileBudget.sheet_attrs`、现有
ChangePlan / PageLayoutPlan 和 apply 守卫。不得新增第二套图幅解析器、compiler、预算类型或执行器；
不得改 PageLayoutPlan/CircuitSpec schema，不碰 connector、dsh-plugin、moveblock 和既有 fixtures。

## 4. 公开行为合同

### preflight 证据

`--preflight` 只接受 `schema=boardwise.draw-preflight/1`、`ok=true`、非空 pageUuid 和合法四元正 pageBox。
拒绝报告、缺图幅、非法 JSON、不可读文件都具名拒绝；不得默认 A4。显式 `--page-box` 与证据不同也拒绝。
compile 的 notes/JSON 记录证据文件、页 UUID 和 SHA-256，既有 `ok/candidates/pages` 语义不变。

### live plan

绑定 live 的页级 plan（含 saved `--layout`）在 compile/build 前重读真实页：无手工图幅时采用真实值；
手工或 preflight 图幅与真实值不同，以 `page-size-mismatch` 拒绝且不写 plan。
单 module 多岛路径也不能因已有图幅而跳过复核。
真实 sheetAttrs 进入既有标题栏与 page budget 推导，不能只写在报告里。
preflight.pageUuid 还必须等于 live 读到的目标页；同尺寸异页以
`page-size-evidence-page-mismatch` 拒绝。显式 `--page` 与只给 `--project/--instance`
的 focused page 走同一次读取。

页编译器当前只消费默认 box-derived 标题栏。真实非空标题栏矩形与该推导不同，
以 `page-title-block-unsupported` 在 compile_page 前拒绝，不得输出“未保护”的假结论；
`Title Block=0` 不拒，仍做保守 box-only packing，并在计划中记录 no-block。

### apply

真实页图幅读不到就是 `landing_sheet_unreadable`，手工 `--page-box` 不再充当替代品。
真实值可读时，继续核对计划的 pageBox 与标题栏矩形；手工声明与真实值冲突同样拒绝。
所有拒绝发生在第一项写动作之前。

## 5. 验收与 negative control

新测试至少覆盖：

1. preflight A3 → compile 的 PageLayoutPlan.page_box=A3；
2. preflight A3 + 手工 A4 → compile 拒绝；
3. 无图幅 / `ok=false` preflight → 拒绝且不默认 1170×825；
4. live A4 + saved A3 → plan 在 compile/build 前拒绝、无 plan；
5. live page plan 无手工 box → 自动采用真实 A4 并记录正确 reservation；
6. apply live source 无 Width/Height + 手工 A4 → 仍拒绝且零写；
7. 既有纯离线显式 page-box 正例不变；
8. 非默认标题栏角位 / inset 在 compile_page 前拒绝，且不输出“NOT protected”假结论；
9. 同尺寸异页证据在显式 page 与 focused page 两种绑定下都拒绝，同页证据通过；
10. 单模块多岛的显式 A3/A4 与异页证据同样在 module compile 前拒绝。

主代理必须独立变异至少两项：绕过 live plan 图幅比对，第 4 项先红；恢复 apply 的
`live_box or stated`，第 6 项先红。每项均 cp 备份、指定测试见红、恢复后 SHA-256 一致再复绿。

聚焦测试：

```bash
.venv/Scripts/python.exe -m pytest \
  tests/test_700aj_page_size_chain.py \
  tests/test_533_island_guard.py tests/test_draw_plan_saved_page.py \
  tests/test_057_draw_page_cli.py tests/test_540_cli_draw.py \
  tests/test_700ai_draw_preflight.py tests/test_doc_claims.py \
  -q -n 6 --dist loadfile --basetemp=.tmp_pt_700aj_main
```

## 6. 兼容矩阵与纪律

| 维度 | 本批口径 |
|---|---|
| 离线 compile/plan | 显式 page-box 诊断路径保留；不声称它是真实页证明 |
| live plan/apply | 必须重读真实图幅；A3↔A4、unreadable 都是写前拒绝 |
| V4 / TEST V4 | 本批只用 fake 离线验收；真机未跑，不声称真机通过 |
| `.epro2/.eprj3`、单/多板、CBB | parser/model 未改，未覆盖 |
| DSH 离线 compile | 不新增 preflight 参数到 TS 工具，不改其输入/ verdict |
| 绘图三关 | 本批不产出交付图；逐脚与视觉不适用，不能拿机器测试冒充 |

零 git 写、零直删、零全量侦察、零真机、零参数凑过。岛间距离/功能分区与多器件+导线 moveblock
分别是后续独立批次，不在本批扩项。

## 7. 交付读数

- 最终扩展聚焦集：**358 passed in 44.00s**（命令见 §5，另加
  `test_054_draw_cli.py`、`test_582_draw_plan_schema.py`、`test_dsh_plugin_sync.py`、
  `test_owner_rules.py`、`test_layer_rules.py`）。
- 本批新测试最终 19 例，覆盖显式/focused page、单模块多岛、saved page、apply 零写、
  非默认标题栏拒绝和离线兼容。
- 主代理两项独立变异均先红，Copy-Item 恢复后 SHA-256 一致，对照 `2 passed`；
  实现代理另有 title-block / page-identity 两项变异。
- 主审、最终哈希和中间文档红项处置见 `evidence/700aj/MAIN-REVIEW.md`。
- 未跑全量 pytest / connector / dsh-plugin / Rust，未接真机，未做图页视觉验收。
