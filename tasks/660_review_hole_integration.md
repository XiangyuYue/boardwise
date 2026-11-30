# 660 — 审查线实板反馈漏洞集成（654–659）

来源：2026-11-30《boardwise 审查线 · 现状与待办》列出的 `643A-1…9` 与 `640A-N2`。
本批只做集成、货架再生成与联合验收；不扩新规则、不碰真机、不跑全量。

## 1. 关闭范围

- 654：空白 Supplier Part 不再成为 `by_lcsc[""]` 等价类；同板同 C 冲突进入 SourceReport 与
  HarvestResult（643A-1/2）。
- 655：跨板 Markdown 的所有动态字段做单行投影，JSON 保留原文，note/title/net/uuid 不能伪造章节
  （640A-N2）。
- 656：Supplier Footprint 不再污染电气 params（643A-3）。
- 657：列表型 placement collector + harvest 全列表消费，同板同位号第二器件不再消失或误算 unused
  （643A-4）。跨页/跨板同名仍明确不在本批射程。
- 658：稳定来源顺序；非空 projectUuid + 收割内容 digest 识别换名副本，分歧内容拒绝合并并披露
  （643A-5/7）。
- 659：冲突点名两侧板名；category 使用真实放置位号；`?`/空白位号不入架但仍算已放置；digest 改散列
  原始 per-placement entries，不受冲突文案影响（643A-6/8/9）。

## 2. 652 锚点补齐

652 后 `test_540_cli_review.py` 与 `test_540_cli_shared.py` 仍钉 173 modules / 25 routes。已按实际新增
两个命令模块重锚为 175 modules、27 个 `register_` 调用、26 个顶层 main 分支，并在注释写明原因。
锚点聚焦：**123 passed in 17.15s**。最终 913 项联合测试再次包含这些文件。

## 3. 货架再生成（真实差分）

不能离线直接覆盖货架：当前 109 个条目都带既有库验证结果。`.tmp_harvest_shelf/refresh.py` 从现有货架
复用 109 个 `(deviceUuid, libraryUuid) -> footprint_name` 答案作为 verifier，只读默认六源与 corrections，
先生成 `.tmp_harvest_shelf/parts.candidate.json`，再审差分，未发起网络/bridge 调用。

实测：before/after 均 **109 entries**，changedEntries=107，字段计数只有 `params: 107`。第二次逐字段
断言证明：library 级 sources/notes 不变；每个条目除 params 外逐字段不变；params 唯一变化是删除
`Supplier Footprint`。备份 `.tmp_harvest_shelf/parts.before.json`，随后才更新 `blocklib/parts.json`。

`python tools/harvest_parts.py --check` 最终输出：
`blocklib/parts.json matches a fresh harvest — the harvest is idempotent`，退出 0。

## 4. 主代理独立变异

子代理自报变异不代替主代理验收。主代理逐项 cp 备份、变异、确认先红、恢复并核对 SHA-256：

| 批 | 主代理变异 | 红项 | 恢复结果 |
|---|---|---:|---|
| 654 | 空白身份判断回 raw truthiness | 1 failed / 3 passed | SHA `d118d983…fe502` |
| 655 | `_md_inline` 不再投影 CR/LF | 3 failed / 4 passed | SHA `698059b9…e473` |
| 657 | harvest 再只消费首件 designator 投影 | 5 failed / 10 passed | SHA `0582ccd8…92fc` |
| 658 | 撤稳定 source_label 来源排序 | 6 failed / 9 passed | SHA `0b00fbd2…cc16` |
| 659 | 冲突出处置空 | 3 failed / 12 passed | 恢复后 SHA `b28f0af8…4001` |

另将同板冲突措辞由 `between boards` 校正为 `between sources`，避免与同板来源说明自相矛盾；
最终联合测试覆盖该改动。

## 5. 最终联合读数（无 deselect、无 skip 新增）

```text
.venv/Scripts/python.exe -m pytest \
  tests/test_654_harvest_identity.py tests/test_655_cross_board_markdown_safety.py \
  tests/test_656_supplier_footprint_param.py tests/test_657_duplicate_designator_harvest.py \
  tests/test_658_harvest_source_identity.py tests/test_659_harvest_evidence.py \
  tests/test_harvest.py tests/test_harvest_verify.py tests/test_board_source.py \
  tests/test_038q17_block_instances.py tests/test_101_b2_parser_hardening.py \
  tests/test_041s2_interconnect.py tests/test_041_cross_board_nets.py \
  tests/test_540_cli_review.py tests/test_540_cli_shared.py tests/test_540_cli_draw.py \
  tests/test_540c_contracts.py tests/test_owner_rules.py tests/test_doc_claims.py \
  tests/test_040b_boards.py tests/test_parts_library.py tests/test_facts_library.py \
  tests/test_datasheet_backfill.py tests/test_select.py tests/test_cut.py tests/test_rehome.py \
  tests/test_102_b3_value_sizecodes.py tests/test_128_classifier_reconciliation.py \
  tests/test_079_datasheet_signs_caps.py tests/test_011d_rules.py \
  -q -n 6 --dist loadfile --basetemp=.tmp_pt_654659_final
```

**913 passed in 40.72s**。此前因旧货架而暂时 deselect 的
`test_the_committed_library_is_exactly_a_fresh_harvest` 与
`test_the_shipped_check_run_needs_no_arguments` 均包含在这 913 项内，已转绿。

## 6. 边界与未做

未跑全目录四线，不写“全仓全绿”；未起 daemon、未上真机、未改真实工程；未做 #87②/⑤、621E4
Python 退役或干净树全量发布闸。跨页/跨板同名 harvest 身份仍未覆盖，不能由 657 外推。所有 git
提交、推送与发布仍需岳另行明确批准。
