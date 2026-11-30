# 654 — harvest 两条高危身份洞（643A-1 / 643A-2）

来源：审查线 654，洞表 `outputs/hole643/a/REPRO.md` 的 **643A-1（高）** 与
**643A-2（高）**。本批只修这两条，643A-3…9 一律不碰。

## 一、合同（本批做什么）

1. harvest 域统一用 **strip 后**的 Supplier Part 判断可收割身份：纯空白与缺失同义 →
   进 `placeholder_devices`，不进 `entries`，也不在 `unused_devices` 里被算成"未使用的真实件"。
   不发明伪 C-number 或第二身份。
2. `SourceReport` 增 `conflicts: list[str]`（默认空）。同板 `_merge` 写 `report.conflicts`；
   `harvest` 把每板 conflicts 汇总进 `result.conflicts`。跨板原有路径不变。
   `_merge` 的字段保留规则不动（保留第一个值，"只记录不裁决"）。
3. 新测试只走公开 `harvest` / `harvest_board` + `library_to_json` / `save_parts` / `load_parts`，
   board model 用 `monkeypatch load_board_source` 返回合成 `LocalProject`（不碰既有 fixtures、
   不读真实工程）。
4. 两项变异（A 空白身份判断回到 raw truthiness；B 同板 `_merge` 再传 `[]`）各自必须先红。

## 二、树状态与备份（开工前）

- HEAD `78a7c3c107d62eb982f7f58b6a2509fa23d4153b`；工作树混合。
- `src/boardwise/engines/harvest.py` 开工前 SHA-256
  `86c1df4a0ce51bb13a86a1fecff16edbd7c8e37f407c64574dca3aa8fd72f0fe`，
  已 `cp` 到 `.tmp_654/harvest.py.orig`（同 hash）。全程未用 git 恢复。
- 未触碰：`PROGRESS.md`、`tasks/TASKMAP.md`、`tasks/648_*`、`tasks/649_*`、
  `src/boardwise/engines/checkup.py`、`tests/test_655_cross_board_markdown_safety.py`
  （后两项为他人未提交改动，本批开工时已存在）、`parsers/board_source.py`、`core/parts.py`、
  `tools/harvest_parts.py`、既有 tests/fixtures、`blocklib/*`、dsh-plugin、绘制线。
- 实现后 `harvest.py` SHA-256 =
  `d118d9834e3a84c8f0e0d704a179e0fbf88edd32c807980b79e08f0f14ffe502`
  （两份变异备份 `harvest.py.mutA_before` / `harvest.py.mutB_before` 同此 hash）。

## 三、改动（只一个源文件）

`src/boardwise/engines/harvest.py`（+45 / −11）：

| 位置 | 改动 |
|---|---|
| 新增 `supplier_part(attributes)` | 唯一一处读 Supplier Part 并 strip 的地方 |
| 新增 `is_curatable(device)` | `bool(supplier_part(...))` —— 可收割身份的唯一定义 |
| `placed_devices` :224 | `device.is_real_part` → `is_curatable(device)` |
| `devices_to_verify` :256 | 手写 strip → `supplier_part(...)` |
| `_entry_for` :354 | 手写 strip → `supplier_part(...)` |
| `SourceReport` :127 | 新增 `conflicts: list[str] = field(default_factory=list)` |
| `harvest_board` :684 | `_merge(existing, entry, [])` → `_merge(existing, entry, report.conflicts)` |
| `harvest_board` :690 | `unused_devices` 的 `device.is_real_part` → `is_curatable(device)` |
| `harvest` :758 | `result.conflicts.extend(report.conflicts)`（仅 ok 板） |
| `__all__` / 模块 docstring | 导出 `supplier_part`、`is_curatable`；规则 3/4 写明"身份是非空白 C-number" |

`board_source.py` 的 `LocalDevice.is_real_part` **未改、未依赖**（shared 锁不在本批）；
harvest 侧不再调用它（`grep is_real_part src/boardwise/engines/harvest.py` 只剩 docstring 一处说明）。

## 四、旧逻辑失败原文（先红）

测试文件写在修复之前，跑旧逻辑（`harvest.py` = 86c1df4a…）：

```
$ .venv/Scripts/python.exe -m pytest tests/test_654_harvest_identity.py -q -n 0 --basetemp=.tmp_pt_654
FAILED tests/test_654_harvest_identity.py::test_blank_supplier_part_is_disclosed_not_shelved
FAILED tests/test_654_harvest_identity.py::test_same_board_same_c_number_two_mpns_records_the_conflict
FAILED tests/test_654_harvest_identity.py::test_same_board_same_c_number_one_mpn_merges_without_conflict
3 failed, 1 passed in 0.58s
```

两条洞的原始断言原文：

643A-1（空白 R + 空白 C 应披露为 placeholder，旧逻辑一个都不披露）：

```
E       AssertionError: assert [] == ['Cap_0402', 'Res_0603']
E         Right contains 2 more items, first extra item: 'Cap_0402'
tests/test_654_harvest_identity.py:167: AssertionError
```

643A-2（同板同 C 不同 MPN，`SourceReport` 没有 conflicts 字段可写）：

```
E       AttributeError: 'SourceReport' object has no attribute 'conflicts'
tests/test_654_harvest_identity.py:235: AttributeError
```

（第三项 `..._one_mpn_merges_without_conflict` 同为 `AttributeError: 'SourceReport' object has no
attribute 'conflicts'`——它是负控，钉"无冲突时为空"。）

说明：初版夹具把同板两个同 C 器件给了不同 library uuid，修复后负控会额外收到
`deviceUuid/libraryUuid disagrees`（真实语义正确：同 C 却指向两个库器件本身就是分歧）。
因此夹具加了 `library_key`（同库器件放两次 = 正常重复），负控才只钉"MPN 一致 → 无冲突"。

## 五、修复后测试（任务书指定命令，真实汇总行）

```
$ .venv/Scripts/python.exe -m pytest tests/test_654_harvest_identity.py tests/test_harvest.py \
    tests/test_harvest_verify.py tests/test_owner_rules.py -q -n 6 --dist loadfile \
    --basetemp=.tmp_pt_654
65 passed in 21.87s
```

恢复变异后复跑同一条命令：

```
65 passed in 40.83s
```

新用例（4 条）：

| 用例 | 钉住什么 |
|---|---|
| `test_blank_supplier_part_is_disclosed_not_shelved` | `" "`/`"   "` 的 R1、C1 都进 `placeholder_devices`；`entries=0`、`real_parts=0`、`unused_devices=0`（含一个未放置的空白身份器件，旧逻辑会算成 1）；`library_to_json(...)["parts"] == []`；`save_parts`→`load_parts` 回读 0 条 |
| `test_missing_supplier_part_stays_a_placeholder` | 缺键（非空白）的既有 placeholder 语义不变（643A-1 的负控） |
| `test_same_board_same_c_number_two_mpns_records_the_conflict` | 1 条 entry、`mpn='MPN-FIRST'`（保留第一个）、`R1@twin`+`R2@twin` 都在、`report.conflicts` 恰好 1 条且同时出现两个 MPN、`result.conflicts == report.conflicts`、`describe` 输出里出现该 C-number、落盘回读仍是 `MPN-FIRST` |
| `test_same_board_same_c_number_one_mpn_merges_without_conflict` | 同 C 同 MPN 正常合并且 `report.conflicts == []`、`result.conflicts == []`（643A-2 的负控） |

## 六、变异（每项至少一条新用例先红，cp 备份 + SHA-256 恢复）

变异 A —— 空白身份判断回到 raw truthiness：
`is_curatable` 的 `return bool(supplier_part(device.attributes))` 改成
`return bool(device.attributes.get("Supplier Part"))`。

```
FAILED tests/test_654_harvest_identity.py::test_blank_supplier_part_is_disclosed_not_shelved
E       AssertionError: assert [] == ['Cap_0402', 'Res_0603']
1 failed, 3 passed in 0.53s
```

红项 **1 条**（`test_blank_supplier_part_is_disclosed_not_shelved`），日志
`.tmp_654/mutA_red.log`。

变异 B —— 同板 `_merge` 再传 `[]`：
`_merge(existing, entry, report.conflicts)` 改回 `_merge(existing, entry, [])`。

```
FAILED tests/test_654_harvest_identity.py::test_same_board_same_c_number_two_mpns_records_the_conflict
E       AssertionError: []
E       assert 0 == 1
1 failed, 3 passed in 0.55s
```

红项 **1 条**（`test_same_board_same_c_number_two_mpns_records_the_conflict`），日志
`.tmp_654/mutB_red.log`。

两次恢复均用 `cp` 备份回写，恢复后 `sha256sum src/boardwise/engines/harvest.py` =
`d118d9834e3a84c8f0e0d704a179e0fbf88edd32c807980b79e08f0f14ffe502`
（与变异前逐字节一致），随后四文件复跑 65 passed。未用 `git checkout --`，未 skip/xfail，
未放宽任何既有断言。

## 七、未覆盖 / 留给后续

1. **冲突文案仍写"between boards"**：同板冲突现在也会被记录，但句式沿用跨板那一句
   （`kept 'MPN-FIRST', other source says 'MPN-SECOND'`）。把文案改成不点板/点板属于
   643A-6（低），本批按合同未动。用例有意只断言子串，不锁死句式。
2. **`devices_to_verify` 的空白身份跳过**没有独立用例：它与 `placed_devices` 共用
   `is_curatable`，变异 A 会连带改变它，但没有单测直接断言"空白身份不去问 bridge"。
3. **读取器侧**（`board_source.py` 对空白 Supplier Part 的读入、`.epro2` 导出格式的同形问题）
   不在本批文件域；合成 board 的 `kind` 只有 `eprj2-local`。
4. **跨板空白桶**没有专项用例：单板已钉，两板各自空白的组合未单独测（修复后两边都是
   placeholder，无 entry 可合）。
5. 643A-3/4/5/6/7/8/9 全部未动；`_merge` 的字段保留规则、`_resolve_keys`、curated 侧车路径未改。
6. 未跑全量、未起 daemon、未碰真机、未跑 `tools/harvest_parts.py` 落盘（因此没有对
   `blocklib/parts.json` 做差分"修好后真实板少几条"的读数——本批不要求，且 CLI 不在合同内）。

## 八、产物

- 源：`src/boardwise/engines/harvest.py`
- 测试：`tests/test_654_harvest_identity.py`
- 备份/日志：`.tmp_654/harvest.py.orig`（旧）、`harvest.py.mutA_before`、`harvest.py.mutB_before`、
  `red_on_old_logic.log`、`red_on_old_logic_first.log`、`green_new_test.log`、
  `focused_suite.log`、`focused_suite_after_restore.log`、`mutA_red.log`、`mutB_red.log`
- pytest 产物：`.tmp_pt_654/`（任务书指定 basetemp，按纪律不直删）
