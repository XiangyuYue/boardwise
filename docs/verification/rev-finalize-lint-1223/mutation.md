# REV-1223 变异验证记录

所有操作均在 worktree `E:\boardwise\.tmp_wt\rev-finalize-lint-1223`；未用 `git checkout/restore`。

## 备份与哈希

- 固定版本备份：`Copy-Item src/boardwise/engines/reviewfinalize.py .tmp_mut/reviewfinalize.orig.py`
- 备份 SHA-256：`2021390189d349b8a21b53257d0621e4db4ac8bd27a55ef5eaba97e7f35964e6`
- 变异前工作文件 SHA-256：同值 `2021390189d349b8a21b53257d0621e4db4ac8bd27a55ef5eaba97e7f35964e6`

## M1：`manual-number-claim` 的 pin-index 豁免变成“总是豁免”

原文（`src/boardwise/engines/reviewfinalize.py`）：

```python
                        if _within_pin_index(pin_spans, start, end):
                            continue
```

变异后：

```python
                        if True:  # MUTATION M1: always exempt manual numbers
                            continue
```

运行：

```
E:\boardwise\.venv\Scripts\python.exe tools/swarm_task.py run-tests --mode focused tests/test_rev1223_finalize_lint.py
```

结果：`7 failed, 45 passed in 0.28s`（`L1 focused failed`）

关键红项：
- `test_electrical_value_claims_still_trigger` 的 6 个参数（`手册规定 60V`、`手册要求 3.3V`、`手册显示上限 1.21V`、`手册规定耐压 60`、`手册规定其 pin 5 耐压 60V`、`手册规定第 5 脚耐压 60V`）均 `AssertionError: assert 'datasheet-claim-forbidden' in []`；
- `test_validate_still_rejects_manual_value_behind_a_pin_index` 同步红。

说明：反向数值测试确实因“对所有手册数字豁免”而红，不是恒真。

恢复：`Copy-Item -Force .tmp_mut/reviewfinalize.orig.py src/boardwise/engines/reviewfinalize.py`

恢复后哈希（备份 / 工作文件）：

```
orig=2021390189d349b8a21b53257d0621e4db4ac8bd27a55ef5eaba97e7f35964e6
work=2021390189d349b8a21b53257d0621e4db4ac8bd27a55ef5eaba97e7f35964e6
```

## M2：否定守卫一律当非否定处理

原文（`_negated_before` 末尾）：

```python
    if nearest < 0:
        return False
    return _negation_connector_ok(connector)
```

变异后：

```python
    if nearest < 0:
        return False
    return False  # MUTATION M2: treat every phrase as non-negated
```

运行：同上（新测试文件）。

结果：`9 failed, 43 passed in 0.34s`（`L1 focused failed`）

关键红项：
- `test_negated_pass_disclosures_are_not_pass_claims` 的 5 个参数（`不作审查通过`、`不作审查通过的表述`、`不做审查通过的结论` 等）全部红；
- `test_negated_manual_number_disclosure_still_survives`、`test_confirmed_word_in_another_clause_is_not_a_crossview_claim[器件封装脚位已确认，跨视图差异未证实]`、`test_validate_accepts_negated_pass_and_pin_index`、`test_validate_accepts_unconfirmed_disclosure_without_literal_suspected` 也红（“未证实”中的“证实”被当作非否定确认）。

恢复：`Copy-Item -Force .tmp_mut/reviewfinalize.orig.py src/boardwise/engines/reviewfinalize.py`

恢复后哈希（备份 / 工作文件）：

```
orig=2021390189d349b8a21b53257d0621e4db4ac8bd27a55ef5eaba97e7f35964e6
work=2021390189d349b8a21b53257d0621e4db4ac8bd27a55ef5eaba97e7f35964e6
```

## 恢复后复跑（转绿）

```
E:\boardwise\.venv\Scripts\python.exe tools/swarm_task.py run-tests --mode focused tests/test_rev1223_finalize_lint.py tests/test_537d_finalize_validation.py
```

结果：`160 passed in 0.59s` / `L1 focused passed 1.39s`
