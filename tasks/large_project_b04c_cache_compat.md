# B04C — PCB runner 新参数的测试缓存兼容与去旁路

> 状态：**主代理最终联合验收通过（2026-12-13）**

## ① 前因后果

B02 给 `run_pcb_review` 增加了 `units` / `board_uuid`，B04 又加了 `on_board`（每个 PCB 文档完成时回调，供 `checkup --file` 落进度、中断时保留已完成单元）。测试侧整文件缓存 `tests/_pcb_cache.py` 只接了 `units` / `board_uuid`，`tests/test_pcb_review_cache.py` 的 `_Recorder` 连 `units` 也没有，于是现有用例红：

```
TypeError: _Recorder.__call__() got an unexpected keyword argument 'units'
tests\_pcb_cache.py:206
FAILED tests/test_pcb_review_cache.py::test_a_caller_that_asks_for_the_geometry_is_never_cached
```

B04 为了绕开这个固定的缓存签名，在 `cli.py` 新增了 `_CheckupPcbBoards(list)` 子类，把 observer 挂在 `boards_out` 的属性上，并由 `pcbreview.run_pcb_review` 用 `getattr(boards_out, "on_board", None)` 读取。那是为测试缺口造的生产旁路：同一条链路有两条入口（关键字 / 属性），生产与测试不再走同一个通道。本批的缺口是「缓存与 runner 签名不一致」，修法是让缓存正式支持第三个参数并删除该旁路，而不是继续加第二条通道。

## ② 当前树状态

- HEAD = `d97ba0d735192a29ae1577bf1420ca8605709a41`，工作树混合未提交（其他文件属于 B01–B04 及绘制线等既有改动）。
- 开工前四个文件与 `.tmp_large_project/b04c/backup/` 逐字节一致：

| 文件 | SHA-256（开工 = 备份） |
|---|---|
| `src/boardwise/cli.py` | `163452A6AF4A8E125154C88B17F809084089F9BFEF11742452B04F48FE1A90DF` |
| `src/boardwise/engines/pcbreview.py` | `A95C651F4C6CCB9E783D6A2377AA5DBF7039B57EFCE1BE536804071633C2E7E9` |
| `tests/_pcb_cache.py` | `73770991DED6E1D484BCCE22E7B07E45C2C8FC413FA1F58EFE6AAD9B93C75A16` |
| `tests/test_pcb_review_cache.py` | `B67F1228B98E5A2C6FE282E44C2C41959F5C73829A32360FC9125E850D80B416` |

- 本批因果 hunk 只有两处生产改动：`_CheckupPcbBoards` 类（含其文档与实例化）与 `pcbreview.py` 的 `getattr(boards_out, "on_board", None)` fallback；其余是测试侧签名与用例。

## ③ 文件域与禁触

只修改：

- `src/boardwise/cli.py` — 删 `_CheckupPcbBoards`、`pcb_boards` 恢复普通 list、`_run_pcb_runner` 增加并转发 `on_board`；
- `src/boardwise/engines/pcbreview.py` — `observer = on_board`，删 fallback；
- `tests/_pcb_cache.py` — 包装器接 `on_board` 并 bypass/转发；
- `tests/test_pcb_review_cache.py` — `_Recorder` 同步三参数 + 三条负例。

新建：本文件、`evidence/large-project-b04c/REPORT.md`。

未触碰：其他 `src/` / `tests/` / `fixtures/` / `contracts/` / `dsh-plugin/` / `connector/` 文件、B01–B04 既有任务书与证据；未改规则、verdict、CLI 参数；未跑全量；未使用 git 写操作；未 `rm`/`unlink`（变异恢复用 `cp`）。

## ④ 交付物与验收

1. 缓存包装器与真实 runner 签名一致：`source_path, model, intent, modules, *, rules, boards_out, units, board_uuid, on_board`。任一显式 scope/observer 传入即 `stats["bypassed"] += 1` 并原样转发；无参调用仍按 `(file digest, cwd, shelf) × (model, intent, modules)` 命中，默认行为与 `boards_out` 原负例不变。
2. `_Recorder` 接收并记录三关键字；新增三条负例，各以 `is` 钉住参数确实到达 runner，并断言 `recorder.calls` 为 2、`bypassed` 为 2。
3. `cli.py` 中 `_CheckupPcbBoards` 全文件不再出现；`pcb_boards` 是普通 `list`，observer 由 `_run_pcb_runner(..., on_board=pcb_observer)` 直传；`pcbreview.py` 只剩 `observer = on_board` 单一关键字通道。
4. 实测（完整读数见 `evidence/large-project-b04c/REPORT.md`）：8 个点名文件 `172 passed, 1 skipped`；`tests/test_040b_boards.py` `18 passed`；B04 中断相关 3 条全过。
5. 变异：把 bypass 条件改成只剩 `boards_out is not None` 后，三条负例全红（`assert 1 == 2`，"the second observed call was served from the cache"）；`cp` 恢复并复核 SHA。

## ⑤ 纪律与红线

未改规则/verdict/CLI 参数；未新增其他 helper；未删除或放宽既有断言；未 skip/xfail；未格式化整文件；未 `git restore` / commit / add；变异与误恢复均用 `cp` 并按 SHA 复核；未跑全量；未接触真实工程、daemon、connector。

## ⑥ 预算与交卷

约 30 个模型步骤（含一次从改动前备份误恢复 `_pcb_cache.py` 后重贴三处 hunk 并复跑）。交卷按「命令 → 原始汇总 → 差异」给读数，并单列缓存负例、变异前后、未覆盖项。
