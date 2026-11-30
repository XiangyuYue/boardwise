# 656 — `Supplier Footprint` 是人类标签，不是电气参数（643A-3）

状态：**src 已修 + 新测试全绿；三条既有测试因"钉住了旧行为/钉住了旧货架"而红，按本批边界不动，留待裁决。**

## 一、前因

`outputs/hole643/a/REPRO.md` 实测：某器件库封面的标题是 `buz-th_bd9.0-p4.00-d0.6-fd`，
同一器件带 `Supplier Footprint='插件,D=9mm'`。`NON_PARAM_KEYS` 漏了这个键，人类标签就按
"电气参数 verbatim"进了 `params`，真实两板 **50/50 条**命中。封装名本身由
`library_footprint_name` 单独负责（规则 2：库自己的拼写），本批只除污染、不动名称判断。

## 二、改动

唯一 src 改动 `src/boardwise/engines/harvest.py`：`NON_PARAM_KEYS` 增一个键。

```python
        "Footprint",
        # The *human* label for the package (`插件,D=9mm`, `0603`), not a
        # parameter: 643A-3 measured it on the shelf for 50/50 real entries.
        # `footprint_name` already carries the library's own spelling.
        "Supplier Footprint",
        "Symbol",
```

不动其他键、不动 `footprint_name`/verdict/CLI/JSON（`params` 少一个键是修复本身的效果，
schema 不变）。654 的两条高危改动原样保留（改前改后同一工作树，仅插入 4 行）。

SHA-256：改前（= 654 未提交态）`d118d9834e3a84c8f0e0d704a179e0fbf88edd32c807980b79e08f0f14ffe502`，
备份 `.tmp_656/harvest.py.bak`（同 SHA）；改后 `d09213d113365213a14138662df65e9b0a34f7a8a377ce79d5b66051b5294387`，
`.tmp_656/harvest.py.fixed` 与之 `cmp` 字节一致。

新测试 `tests/test_656_supplier_footprint_param.py`（6 条）：
`parameters_of` 层 3 条（键被滤掉 / 真实参数逐字保单位 / 既有身份键与 `@`·空值·`null` 仍被滤），
`_entry_for`→公开 `harvest` 层 3 条（entry.params 不含人类标签且恰等于真实参数集、
`footprint_name` 仍是库文档标题 `buz-th_bd9.0-p4.00-d0.6-fd`、无该键时输出不变）。
合成板走 monkeypatch `load_board_source`，未碰任何 fixture 文件。

## 三、旧逻辑红（先红后改）

修复前跑新测试文件：

```
FAILED tests/test_656_supplier_footprint_param.py::test_supplier_footprint_is_not_a_parameter
FAILED tests/test_656_supplier_footprint_param.py::test_existing_identity_keys_stay_filtered
FAILED tests/test_656_supplier_footprint_param.py::test_harvested_entry_params_exclude_the_human_label_but_keep_the_name
FAILED tests/test_656_supplier_footprint_param.py::test_human_label_does_not_leak_through_a_real_board_shaped_device
4 failed, 2 passed in 0.54s
```

原文一条：`AssertionError: assert 9 == (9 - 1)`，`len(entry.params)` 9 个键里含
`Supplier Footprint`。两条 passed 的是控制组（真实参数逐字、无该键时不变）——它们必须在旧逻辑下也绿。

## 四、修复后真实汇总（任务书命令原文）

```
.venv/Scripts/python.exe -m pytest tests/test_656_supplier_footprint_param.py tests/test_654_harvest_identity.py \
  tests/test_harvest.py tests/test_harvest_verify.py -q -n 6 --dist loadfile --basetemp=.tmp_pt_656
→ 3 failed, 53 passed in 46.64s
```

新测试 6 条 + 654 的 4 条 = `10 passed`（单跑该两文件）。三红逐条如下，**全部是本批不敢动的东西**：

1. `tests/test_harvest.py:487`（`test_a_real_entry_carries_the_library_vocabulary_footprint_name`）
   直接钉住泄漏本身：`assert part.params.get("Supplier Footprint") == "0805"` →
   `AssertionError: assert None == '0805'`。要复绿须把该断言改成 `not in`，属"既有测试"。
2. `tests/test_harvest.py::test_the_committed_library_is_exactly_a_fresh_harvest` —— 货架
   `blocklib/parts.json`（已跟踪、干净）里 **107 处** `Supplier Footprint`，重新 harvest 后自然不等。
3. `tests/test_harvest_verify.py::test_the_shipped_check_run_needs_no_arguments` —— 同一根因：
   `--check` 拿旧货架比对，`assert code == 0` 失败。

基线反证（同一台机、修前文件）：这三条 `3 passed in 5.72s`，即三条红是本修复造成的，
不是本来的坏测试。另用 `.tmp_656/compare_shelf.py`（只读）证明差异**只有这个键**：

```
entries: fresh 109 | shelf 109
params carrying the key: fresh 0 | shelf 107
params identical as-is: False
full entries identical once the key is stripped from BOTH sides: True
```

## 五、变异验证

从 `NON_PARAM_KEYS` 删掉 `"Supplier Footprint"`（连同三行注释）→ `sha256` 回到
`d118d9…ffe502`（与修前文件字节相同）→ 新测试文件 `4 failed, 2 passed`（红项与第三节同四条）。
`cp .tmp_656/harvest.py.fixed src/boardwise/engines/harvest.py` 还原，`sha256` = `d09213d1…294387`，
`cmp` 字节一致，复跑新测试 `6 passed`。

## 六、边界与未覆盖

- 只改 `src/boardwise/engines/harvest.py`；未碰 core/parts/tools/board_source、fixtures、blocklib、
  `PROGRESS`/`TASKMAP`、`checkup`、654/655 新文件、绘制线。零 git 写、零 `rm`/`unlink`、零全量、
  零真机零 daemon。
- **未做（需裁决）**：①`test_harvest.py:487` 那条断言要改成"不含该键"——按 643A-3 它钉的是缺陷，
  但本批不许动既有测试；②`blocklib/parts.json` 需按新逻辑重生成（107 条少一个键）才能复绿后两条
  与 `--check` 冒烟，属 blocklib 禁区。两者任一落地前，本模块**不能算全绿**。
- 未扩 643A-4…9；`parameters_of` 的其它豁免（`@` 前缀、空串、`null`）行为未改。


## 七、660 集成闭环（2026-11-30）

上述两项待裁已在集成批处理：`tests/test_harvest.py` 的旧断言改为明确禁止该键进入 params；
货架候选保留 109 份既有库验证答案，逐字段证明只有 107 条 params 删除 `Supplier Footprint` 后
才更新 `blocklib/parts.json`。`tools/harvest_parts.py --check` 退出 0；先前两条 deselect 已包含在
最终 **913 passed** 中并转绿。证据 `tasks/660_review_hole_integration.md` §3/§5。
