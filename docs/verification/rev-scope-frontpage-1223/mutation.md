# rev-scope-frontpage-1223 变异验证

备份：`Copy-Item -Force src/boardwise/engines/checkup.py .tmp_mut/checkup.py.bak`，
未使用 `git checkout/restore`。基线 SHA-256（变异前/每次恢复后均核对）：

`9D3CD6CD5F67383C986EB9F227131F5BB17BFA4C6B7C82F4F1C77837AB858886`

## M1 — 重号桶归桶条件永不命中

变异：把 `_BUCKET_DUPLICATE = "conn-duplicate-designators"` 改为
`_BUCKET_DUPLICATE = "__mutated_duplicate__"`，使 `conn-duplicate-designators`
永不进入「同位号多符号/重号」桶。

- 变异后 `run-tests --mode focused tests/test_rev1223_frontpage_scope.py`：
  `2 failed, 4 passed in 0.26s`，失败包含桶计数/截断断言与注入用例（重号 finding 不再入桶）。
- 恢复：`Copy-Item -Force .tmp_mut/checkup.py.bak src/boardwise/engines/checkup.py`；
  恢复后 SHA-256 `9D3CD6CD5F67383C986EB9F227131F5BB17BFA4C6B7C82F4F1C77837AB858886`
  （`MATCH=True`）。
- 复跑：`6 passed in 0.19s`（`L1 focused passed 1.06s`）。

## M2 — 作用域未配对 PCB 清单输出条件变异为 if False

变异：把 `render_review_scope_markdown` 中
`if not unmatched:`（唯一出现，occurrences=1）改为 `if False:`，使未配对清单输出分支
永不生效。

- 变异后 `run-tests --mode focused tests/test_rev1223_frontpage_scope.py`：
  `1 failed, 5 passed in 0.27s`，失败为
  `test_single_board_scope_section_lists_board_and_pcb`（首屏作用域断言不通过）。
- 恢复：`Copy-Item -Force .tmp_mut/checkup.py.bak src/boardwise/engines/checkup.py`；
  恢复后 SHA-256 `9D3CD6CD5F67383C986EB9F227131F5BB17BFA4C6B7C82F4F1C77837AB858886`
  （`MATCH=True`）。
- 复跑：`6 passed in 0.18s`（`L1 focused passed 1.03s`）。

## 说明

两次变异均先红后恢复绿，且恢复以 SHA-256 证明文件与备份逐字节一致。M1 直接钉住
五桶分类条件；M2 直接钉住作用域小节中未配对 PCB 清单的渲染条件；`scopeNote` 的
单板/多板分支另有独立断言（多板用例要求出现「不得将单板结论外推为整机结论」）。
