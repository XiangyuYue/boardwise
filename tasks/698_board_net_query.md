# 698 — 多板工程显式选板后的网表查询

- 状态：实现完成（2026-11-15），聚焦绿+三变异先红后 cp/SHA 复原，待主代理独立复验与 DSH 全量/build。
- 来源：652 多板只拒绝；041 S1 已有 BoardRef/NetInstance 与同名不相连合同。只读调研确认真实 MOTOR 夹具可验证两板不同成员集，CBB 内部与声明边投影不应在本批做。
- 归属：shared 查询底座 + 两线独立 CLI/DSH 薄出口。

## 1. 选板合同

在 `core/netlist.py` 增加唯一共享 helper（不新建第二套查询/语义模块）：

```python
project_netlist_view(model, board_uuid=None) -> (NetlistView, board_info | None)
BoardSelectionError(kind, message)
```

- `model` 可以是单 DesignModel 或带 `boards` 的 ProjectModel；BoardModel 继承 DesignModel 的既有事实不变。
- 未给 `board_uuid`：单板返回 `(view, None)`，多板仍按现有 `multi-board-project` 拒绝；
  **单板未给 flag 的 stdout 必须与当前逐字节相同**。
- 给定：只按 BOARD `uuid` 逐字匹配，返回 `(view, {uuid,title,pageUuids})`；title 不可替代 uuid，
  不用页 uuid、序号、board#0 或位置猜测。
- 空/空白 flag、未命中、重复 uuid、隐式空 uuid 分别具名拒绝；重复 uuid 不 first-wins。
  建议闭集：`unknown-board` / `ambiguous-board-uuid` / `non-addressable-board`；多板未给沿用
  `multi-board-project`，避免破坏既有 refusal 词。
- 选板发生在 CLI 层，`answer_query`/`answer` 仍只收一个 view，保持纯函数。
- 仅在实际给定并成功选板时，顶层增加 `board:{uuid,title,pageUuids}`；不改变
  `boardwise.netQuery/1`、四组 query、relation 或既有成员字段。
- 选中 0 器件 0 网板仍走既有 empty-model exit 3，并在消息中点名 uuid；不得当干净板。

两个命令新增 `--board UUID`；DSH 两个工具新增可选 `board`，只转发非空值。
不传 `--interconnect`，不投影 proven/unproven 跨板边，不合并任何同名网。

## 2. 文件域

- `src/boardwise/core/netlist.py`：共享选板 helper/异常，不改现有 NetlistView 查询语义。
- `src/boardwise/commands/reviewnet.py`、`drawexplain.py`：删除各自重复的 `_view_of` 选择逻辑，
  统一调用 shared helper；增加 `--board` 与输出 board 键。
- `tests/test_698_board_net_query.py`（新）、`test_652_review_net.py`、`test_652_draw_explain.py`。
- `dsh-plugin/src/net-queries.ts`、`tests/net-queries.spec.ts`：board 参数与 argv。
- `dsh-plugin/README.md`、`docs/circuit-semantics.md`、`docs/review-sop.md`。
- `tests/test_dsh_plugin_sync.py`、`contracts/cli/v1.json`（官方生成）、本任务书。
- 备份/日志 `.tmp_698/`。

禁改：041 派生/报告、interconnect、parser/board_partition、CBB、fixtures、其他 DSH 文件、
生产规则/绘制算法、版本/真实工程。563C 的 partKind 与 697 的双端 source-id 必须保留。

## 3. 验收与负例

1. 单板无 `--board` 输出逐字节不变；单板给正确 uuid 可选中并带 board 键。
2. MOTOR 两板各查一次 GND/总结：成员只能来自选中的板；第二板不得出现第一板的 44 个成员。
   共享网名只作为各板自己的名字，不焊接。
3. title、未知 uuid、空值、重复 uuid、隐式空 uuid 全部具名拒绝；不读 query/不 first-wins。
4. CBB 源页形成的空板若作为合成/真实可读样本选中，exit 3 且点名 uuid，不崩溃。
5. 两 CLI 同板同问题 JSON 一致；DSH 精确 argv；697 双端 source-id 与 563C partKind 邻域不回归。
6. 聚焦：698/652/563C/563/041/041S2/owner/layer/540 CLI/DSH sync/CLI contract；
   DSH net-queries+register+typecheck。独立 basetemp，不跑全量。
7. 两项变异：helper 退回 boards[0] 必须红；title 也能选中或重复 uuid first-wins 必须红。
   cp 备份、cp 恢复并核 SHA-256。主代理独立复验后跑 DSH 全量/build。

零 git/worktree、零 rm/unlink/rmSync、零全量 pytest、零真机、零 bump/pack/deploy/release。
子代理最多 35 步/25 分钟，交卷给真实板 uuid/成员读数、命令→汇总、变异与未覆盖项。

## 4. 明确不做

CBB 块内部展开、从 META.source 猜实例到内部页、041 S3/S4、--interconnect、跨板同名相连、
声明边第二派生、隐藏 CBB 源页板。上述均需新证据或独立任务书。

## 5. 交卷（子代理，2026-11-15）

真实 MOTOR 夹具 `tests/fixtures/ProPrj_高速电机控制器_2026-09-16.epro2` 的两块板（只读取自容器）：

| BOARD uuid | title | pageUuids | 器件/网/脚 | `GND` | `MOTA` |
|---|---|---|---|---|---|
| `d4e25055678bdfd7` | 控制板 | `4bf0bbc744593a2a` | 114 / 96 / 427 | 44 成员 | 2（`R41.1`,`U4.10`） |
| `6e067d9e017e2d90` | 驱动板 | `e53f0aaaad1737ae` | 49 / 43 / 192 | 无此网（unknown-net） | 15（不含 `R41.1`） |

- helper：`core.netlist.project_netlist_view(model, board_uuid=None)` + `BoardSelectionError`
  （闭集 `multi-board-project` / `empty-board-flag` / `unknown-board` / `ambiguous-board-uuid` /
  `non-addressable-board`，均 `ValueError` 子类）；两个命令删掉各自的 `_view_of`。
- 单板无 flag 逐字节：把改动前三个模块恢复进 `.tmp_698/base/src` 后与现树逐字节 `cmp`，
  `review-net --summary/--part/--from+to`（55 859 / 44 623 / 467 B）与 `draw explain --summary/--part` 全等。
- 变异（cp 备份 + cp 还原，SHA-256 前后同为 `6c8d93b9…69b780`）：M1 退回 `boards[0]` → 17 failed；
  M2a title 可选中 → 2 failed；M2b 重复 uuid first-wins → 1 failed。
- 未覆盖：CBB 源页形成的**真实**空板（用合成两板模型验 exit 3 点名 uuid，真实空板需另找夹具）；
  041 声明边/`--interconnect` 本批明确不做；DSH 全量与 build 留主代理。


## 5. 主代理独立验收（2026-12-01）

- 关键 diff 亲审：shared helper 只按 BOARD uuid 逐字选板，两个命令统一调用；真实 MOTOR 两板
  `d4e25055678bdfd7` / `6e067d9e017e2d90` 的 GND/MOTA 成员不串板，单板无 flag 输出不变。
- Python 完整影响面 **488 passed**；恢复后 698 **30 passed**。DSH typecheck/test/build 通过，
  **245 passed / 1 skipped**；net-queries 恢复后 **12 passed**、typecheck 通过。
- 初审发现 DSH trim uuid 与逐字合同冲突，已返修为：空白/前后留白在 spawn 前拒绝，合法原值原样转发。
- 父级变异：title 也可选中 → **2 failed / 28 passed**；重复 uuid first-wins →
  **1 failed / 29 passed**；DSH 吞掉前后留白 → **1 failed / 11 passed**。均 cp 恢复，
  netlist SHA-256 `6c8d93b98322313f6ee61ffd798b0e5bb4ac831aa1c4b6ebcf4cfdf88369b780`，
  net-queries SHA-256 `8441d51b02837f600f105164ad1af049a6bbf07edd1d5f6200d3840a08bcc652`。
- 状态：工作树完成、未提交未推送、未 pack/deploy、未做新真机。CBB 内部、--interconnect、
  跨板声明边投影与真实 CBB 空板样本未覆盖。
