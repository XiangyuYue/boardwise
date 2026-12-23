# sh-cli-pcbscope-1223 变异验证

备份：`Copy-Item -Force src/boardwise/cli.py .tmp_mut/cli.py.bak`；改前/恢复后
SHA-256 均为 `806836d4b37511a5c59a544ab8c9bf9a49cb3b983602f0a228c783fd2db37711`（两次均核对相等）。
全程未用 `git checkout/restore`。

## M1 — partial/resume 键退回逐 unit 两参（丢消歧）

把 `pcb_order_keys = pcb_resume_keys(pcb_order_units)` 改成
`pcb_order_keys = [pcb_resume_keys([unit])[0] for unit in pcb_order_units]`（单元素列表无消歧，
等价旧两参键）。

```
FAILED tests/test_sh1223_cli_pcbscope.py::test_ambiguous_pcb_resume_keeps_both_units_apart
1 failed, 3 passed in 5.64s
L1 focused failed  6.48s  ...\focused-6dea392b69\result.json
```

恢复后：

```
806836D4B37511A5C59A544AB8C9BF9A49CB3B983602F0A228C783FD2DB37711
806836D4B37511A5C59A544AB8C9BF9A49CB3B983602F0A228C783FD2DB37711
4 passed in 6.06s
L1 focused passed  6.78s  ...\focused-564c5f0b7e\result.json
```

（当时新测试文件尚未追加 finalize 用例，故为 4 passed。）

## M2 — 关闭 footprintScope.checked==false 门控

把 `_completion_body` 的 incomplete 条件里 `or pcb_footprint_unchecked` 改成
`or False  # M2: gate disabled`（`verdictWhy` 追加句与 completion 键仍保留，只关 verdict 门）。

```
FAILED tests/test_sh1223_cli_pcbscope.py::test_completion_regate_reads_footprint_scope_without_other_errors
1 failed, 3 passed in 6.27s
L1 focused failed  7.14s  ...\focused-5bc6f281da\result.json
```

**如何排除其他 ERROR 干扰**：该用例不走完整 checkup，而是构造中性 `_completion_from_report`
输入（`errorCount=0`、`errors=[]`、无未审、无待分诊、架构 4/4 填满、coverage 用
`_clean_coverage()`），只把 `pcb_review.boards[].footprintScope` 置为 `checked: false /
ambiguous-partition`。M2 下其余条件全满足，verdict 变成 `complete`，所以失败只可能来自新门控；
同文件另两个负控（`checked: true`、无 `footprintScope`）在变异前后都保持 `complete`。
端到端 checkup 用例另外断言真实报告里 `pcb-footprint-consistency` 无 ERROR、门控为唯一新增
披露，但 M2 的判红证明由上述隔离用例承担。

恢复后：

```
806836D4B37511A5C59A544AB8C9BF9A49CB3B983602F0A228C783FD2DB37711
806836D4B37511A5C59A544AB8C9BF9A49CB3B983602F0A228C783FD2DB37711
4 passed in 5.75s
L1 focused passed  6.52s  ...\focused-7dc0409865\result.json
```
