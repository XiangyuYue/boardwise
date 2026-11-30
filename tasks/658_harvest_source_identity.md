# 658 — harvest 的「来源身份与顺序」链（643A-5 / 643A-7）

来源：审查线 658，洞表 `outputs/hole643/a/REPRO.md` 的 **643A-5（中）** 与 **643A-7（低）**。
本批只修这一条链，643A-6 / 643A-8 / 643A-9 一律不碰。

## 一、合同（本批做什么）

1. **来源遍历按 `source_label` 稳定排序**。合并「保留第一个值」的规则不动（`_merge` 一字未改），
   但「第一个」从此是**标签序**第一个，不是命令行里先打的第一个。同一输入集合任意参数序 →
   同一 `library_to_json` 字节、同一 `conflicts` 序列、同一保留字段。`result.sources` / `describe`
   顺序随稳定排序变化，属本批合同。
2. `harvest_board` 从 `LocalProject` 带出 `project_uuid`，并算出**收割内容 digest**。
   digest 只覆盖「这块板交出的东西」：规范化 entries、placements、抽象/悬空设备、未放置件数、
   板内分歧。**路径与文件名不参与**：`provenance.source` 剔除、designator 的 `@板名` 后缀削掉。
   `SourceReport` 新增三个带默认值的字段（`project_uuid` / `content_digest` / `duplicate_of`），
   旧构造点零改动，向后兼容。
3. **非空 project_uuid 相同**才进入身份判定（uuid 读不出 = 空 = 不判定，绝不拿标题/路径推）：
   - digest 相同 → 同一工程的副本：稳定序第一的源入架，后续源标 `duplicate_of`、写
     `skipped_reason`、显式跳过合并。不产生 `R1@old`＋`R1@new` 假历史，`library.sources` 不重复。
   - digest 不同 → 同 uuid 内容分歧：后续源不合并、不当两块板、也不覆盖；`skipped_reason` 与
     `result.conflicts` 都点名 uuid 与两个来源。
4. **无 uuid（`.epro2`）保持旧合并/幂等路径**；同一路径列两次仍幂等。顺带把 `library.sources`
   改成「同一标签只列一次」（它本来就是集合语义，`library_to_json` 早就 `sorted(set(...))`，
   这条只影响内存列表）。

## 二、树状态与备份（开工前）

- HEAD `78a7c3c`；工作树混合未提交（654/655/656/657 与 `PROGRESS`/`TASKMAP` 等他人 hunk 全在）。
- `src/boardwise/engines/harvest.py` 开工前 SHA-256
  `0582ccd854a1e1bd96434c238751d419702d747219a744a182917491ef7b92fc`，
  已 `cp` 到 `.tmp_658/harvest.py.orig`（同 hash）。全程未用 git 恢复。
- 未触碰：`checkup.py`、`parsers/board_source.py`、`parsers/schematic.py`、`core/*`、`tools/*`、
  既有 tests/fixtures、`blocklib/*`、`PROGRESS.md`、`tasks/TASKMAP.md`、其他批任务书与测试、
  绘制线。零 git 写、零 `rm`/`unlink`、未起 daemon、未读真实工程。
- 实现后 `harvest.py` SHA-256 =
  `0b00fbd2ec588755ccfe90a6f0bd357e74575721f66be5913f934ac9c6f4cc16`
  （备份 `.tmp_658/harvest.py.fixed` 同此 hash；diff 原文件 +148 / −4 行）。

## 三、改动（一个源文件 + 一个新测试）

`src/boardwise/engines/harvest.py`：

| 位置 | 改动 |
|---|---|
| `SourceReport` | 新增 `project_uuid` / `content_digest` / `duplicate_of` 三个默认空串字段 |
| 新增 `_unboarded(designator)` | `"R1@board"` → `"R1"`：比内容时削掉文件名 |
| 新增 `content_digest(report, entries)` + `_digest_entry` | sha256 over `{entries, placements, abstract, dangling, unused, disagreements}`，JSON 排序键 |
| `harvest_board` | `report.project_uuid = project.project_uuid`；收尾 `report.content_digest = content_digest(...)` |
| 新增 `_project_identity_conflict(report, label, representatives)` | 返回 `(skip_reason, conflict)`；副本 → `duplicate_of`；分歧 → 两条文本；无 uuid → 双空 |
| `harvest` | `for path in sorted(sources, key=(source_label, str(path)))`；命中身份判定即跳过合并；`library.sources` 去重追加 |
| `__all__` | 增 `content_digest` |

`tests/test_658_harvest_source_identity.py`（新，15 个用例，全部走公开 `harvest` +
`monkeypatch load_board_source` 合成板，不碰真实工程与既有 fixtures）：副本换名（A,B / B,A）
只留一个物理历史且代表源稳定、副本换序字节一致、digest 无视文件名、同 uuid 分歧被拒并点名
（两种序结论相同）、digest 覆盖 entries 之外的收割事实、不同 uuid 同内容不合并、无 uuid 旧合并路径、
同路径列两次幂等、真冲突换序 JSON/MPN/value/conflicts 完全一致、无冲突换序一致。

## 四、旧逻辑先红（改代码前，原 SHA 0582ccd8）

`.venv/Scripts/python.exe -m pytest tests/test_658_harvest_source_identity.py -q -p no:randomly
--basetemp=.tmp_pt_658_red` → **15 failed in 0.77s**，红因原文含：

```
E       AttributeError: 'SourceReport' object has no attribute 'content_digest'   (×2)
E       AttributeError: 'SourceReport' object has no attribute 'duplicate_of'
E       AttributeError: 'SourceReport' object has no attribute 'project_uuid'
E       AssertionError: assert ['R1@a', 'R1@b'] == ['R1@a']    ← 副本灌水
E       AssertionError: assert ['R1@a', 'R1@b'] == ['R1@a']    Left contains one more item: 'R1@b'
E       AssertionError: assert ['src658/e1.e...658/e1.eprj2'] == ['src658/e1.eprj2']  ← 同路径重复
E       AssertionError: assert ['src658/b.ep...c658/a.eprj2'] == ['src658/a.ep...c658/b.eprj2']
E       AssertionError: assert ['a', 'b'] == ['b', 'a']        ← sources 顺序随参数序
E       AssertionError: assert 'MPN-SECOND' == 'MPN-FIRST'     ← 保留值随参数序翻转
E       AssertionError: assert 'MPN-B' == 'MPN-A'
E       assert b'{"kind": "b..."version": 2}' == b'{"kind": "b..."version": 2}'   (×2，字节不同)
```

## 五、改后真实读数

```
.venv/Scripts/python.exe -m pytest tests/test_658_harvest_source_identity.py \
  tests/test_654_harvest_identity.py tests/test_656_supplier_footprint_param.py \
  tests/test_657_duplicate_designator_harvest.py tests/test_harvest.py \
  tests/test_harvest_verify.py tests/test_owner_rules.py \
  -q -n 6 --dist loadfile --basetemp=.tmp_pt_658 \
  --deselect=tests/test_harvest.py::test_the_committed_library_is_exactly_a_fresh_harvest \
  --deselect=tests/test_harvest_verify.py::test_the_shipped_check_run_needs_no_arguments
→ 99 passed in 29.19s
```

两条 deselect 是 656 预期差分（`blocklib/parts.json` 待末批统一重生成），本批未修、未碰。

影响面顺带复跑（同为 harvest 的下游/邻居，均未改一行）：

```
pytest tests/test_040b_boards.py tests/test_parts_library.py tests/test_facts_library.py \
  tests/test_datasheet_backfill.py tests/test_select.py tests/test_cut.py tests/test_rehome.py \
  tests/test_102_b3_value_sizecodes.py tests/test_128_classifier_reconciliation.py \
  tests/test_079_datasheet_signs_caps.py tests/test_011d_rules.py tests/test_board_source.py \
  -q -n 6 --dist loadfile --basetemp=.tmp_pt_658_sw
→ 423 passed in 14.22s
```

## 六、变异（各先红，`cp` + SHA-256 恢复复绿，未用 git 恢复）

| 变异 | 改法 | 新测试读数 | 恢复 |
|---|---|---|---|
| M1 撤稳定排序 | `harvest` 的 `sorted(sources, key=…)` → `for path in sources:` | **6 failed, 9 passed**：副本[order1]、副本换序字节、同 uuid 分歧[order1]、分歧换序、不同 uuid[order1]、真冲突换序[order1] | `cp .tmp_658/harvest.py.fixed` → SHA `9116695d…` 复绿 15 passed |
| M2 禁 project_uuid 副本判定 | `_project_identity_conflict` 的 `if not uuid:` → `if True:`（恒返回双空） | **5 failed, 10 passed**：副本[order0][order1]、同 uuid 分歧[order0][order1]、digest 覆盖收割事实 | 同上 → SHA `9116695d…` 复绿 15 passed |

两项变异跑在 SHA `9116695d…` 那份镜像上；之后只把 `content_digest` 加进 `__all__`（纯导出）并补了
模块 docstring 第 4 条（注释同步），代码路径一字未动，最终 SHA 变 `0b00fbd2…`，新测试仍 15 passed，
上表 99 passed 的汇总就是这份终稿（`0b00fbd2…`）跑的。

M1 下 `test_agreeing_projects_are_order_independent_too` 仍绿，因 `entry_to_json` 对 designators
做 `sorted(set(...))`——这条本来在旧逻辑就成立（REPRO 已记「无冲突时换序字节不变」），保留作控制组。

## 七、未覆盖 / 留给后续

- `blocklib/parts.json` 未重生成（末批统一），两条 656 差分红项未修、未陪跑。
- 643A-6（冲突 note 不点板名）、643A-8（category 用 device designator）、643A-9（`?` 位号）
  按派单不做，`_merge` 的冲突文案未改。
- 一个工程三份以上副本只测到两份；逻辑上第 2、3 份都对比代表源，未单列用例。
- `.epro2` 读取器不产 `project_uuid`（空），因此 epro2 板之间永远走旧合并路径——本批有意如此，
  未给 epro2 造 uuid。
- `describe` 对副本打印 `skip <board>: a copy of the project already harvested from …`，
  形状与「读不了的板」相同，只靠文本区分；未加独立段落（合同只要求「看得出未重复计入」）。
- 一次性产物：`.tmp_658/`（原文件/修复后/变异备份）与 pytest basetemp `.tmp_pt_658*`
  （均 gitignored，未删除）。
