# 707：集成推送前的派生断言收尾

## 背景与边界

用户要求把当前两线改动全部提交推送。联合聚焦回归实测 **1288 passed / 2 skipped /
23 failed**。其中 21 项属于已有任务 `tasks/700v3_repose_live.md` 的先红功能测试，另两项是：

1. `tests/test_113_flyback_grammar.py::test_the_flyback_page_is_refused_and_says_which_relations_are_left`
   仍断言旧反激页拒绝，但当前编译已成功。需要按当前真实输出更新为有意义的成功/拒绝合同，
   不能只把 `not placed.ok` 改成 `placed.ok` 后留下后续失败断言，也不能伪造视觉或整页验收。
2. `tests/test_540_cli_review.py::test_owner_manifest_covers_review_commands` 仍钉 175，
   当前 manifest 因新增 `engines/islandedit.py` 已为 176。更新注释与计数，owner/layer 规则本身不变。

本批只允许修改上述两个测试文件与 `.tmp_707/`、`.tmp_pt_707*`。不得改生产代码、fixtures、
700V3 文件、其它任务书或文档，不得跑全量、git 写、删除或部署。

## 验收

- 子代理先打印并审查当前反激编译结果及相邻测试，明确它证明的是哪一层能力；新断言必须
  对真实结果有因果性，不能用空断言、删除整段或放宽旧判据凑绿。
- 若当前结果只是候选而非通过可读性/连通/视觉闸，必须如实写清，不能宣称整页通过。
- 运行 `test_113`、`test_540_cli_review`、`test_owner_rules`、`test_layer_rules` 与
  `test_doc_claims.py`，`-n 6 --dist loadfile`、独立 basetemp。
- 至少一个针对新断言的反向检查：保留旧 `not placed.ok` 必须失败；owner 仍写 175 必须失败。
- 交回真实编译摘要、修改点、测试命令与读数，最多 20 步/20 分钟，零 git 写。
