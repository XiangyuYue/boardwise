# rev-dup-bom-rule-1223 规则合同

## 1. 范围与不变项

本批只改 `src/boardwise/rules/connectivity.py` 里的
`DuplicateDesignators`，新增 `tests/test_rev1223_dup_bom_rule.py`，并（经 lead
逐次授权扩充白名单）只更新两个旧批次测试函数的阶段承诺。`id`
（`conn-duplicate-designators`）、`title`、`level`、`check()`/`outcomes()`
签名、`Outcome`/`Finding` schema 均不变。解析器、模型字段、`Finding` 和
报告渲染均不在本批改动范围。

规则的输入仍是 `duplicate_designators`（同页重号）与
`cross_page_designators`（同板跨页重号）；`cross_board_designators` 继续完全不读。
读取每个副本事实的唯一来源是
`model.duplicate_placement_flags[name]`。

## 2. 无 flags 默认路径：零变化

对某个重号位号 `name`，只要满足下列任一条件，就走原来的旧路径，输出与基线逐字一致：

- `getattr(model, "duplicate_placement_flags", None)` 不是 `dict`、是空 `{}`，
  或没有 `name` 键；
- `flags_map.get(name)` 不是 `list`，或长度 `< 2`；
- 列表里有任一项不是 `dict`（保守回退）。

旧路径就是：同页重复 `message = "{name} is used by more than one placed part on
one page; the model kept the first placement"`、`evidence = ["duplicate
designator {name}"]`、`severity = "ERROR"`；跨页重复使用原有的页列表消息与
`designator {name} on N pages: ...` evidence，仍是 `"ERROR"`。手造
`DesignModel`、KiCad/`.enet` 模型、per-page 合并模型的该字段默认就是 `{}`，
因此旧行为不受影响。`cross_board_designators` 即使在 flags 中被人工填了别的板名，
也不产生任何 finding（553 不变）。

## 3. 有足够 flags 时的三档分流

### 3.1 判定谓词

与 `core.model.output_exclusions` 的显式否定口径一致：

```text
neg(v) := v is False or (isinstance(v, str) and v.strip().casefold() in {"no", "false"})
pos(v) := v is True  or (isinstance(v, str) and v.strip().casefold() in {"yes", "true"})

bom_neg = bool(has_add_into_bom) and neg(add_into_bom)
pcb_neg = bool(has_convert_to_pcb) and neg(convert_to_pcb)
bom_pos = bool(has_add_into_bom) and pos(add_into_bom)

explicitly_unmounted = (bom_neg or pcb_neg) and not bom_pos
```

- 只会识别布尔单例 `False`/`True` 和去首尾空白、忽略大小写的字符串
  `no`/`false`、`yes`/`true`；`""`、空白串、`None`、其它字符串、数值 `0`/`1`
  都不算显式否定或肯定（`0`/`1` 不是 `is False`/`is True`）。
- `has_*` 为假表示解析结果未声明该键；即使手工塞入值也不参与判定。
- 矛盾标志 `Add into BOM=yes` 且 `Convert to PCB=no` 时 `bom_pos` 为真，
  `explicitly_unmounted` 为假：不当作「明确不贴」，不做静默豁免。两副本都矛盾时
  落 ERROR；一份矛盾、另一份确实不贴时为 WARN，绝不会是 INFO。

### 3.2 三档表

令 `n = len(placements)`，`k =` 满足 `explicitly_unmounted` 的副本数
（`n >= 2`）。`Outcome.subject` 始终是纯位号 `name`，`Outcome.rule_id = self.id`，
三档的 `Outcome.state` 均为 `"VIOLATION"`。

| 档 | 条件 | severity | message / evidence |
| --- | --- | --- | --- |
| 1 INFO | `k == n`（全部明确不贴） | `INFO` | 写明有 N 个放置、全部声明不贴 BOM 或不转 PCB，属图面停放/不贴副本而非投板装配冲突；保留重复位号对图纸阅读/网表覆盖的提醒。evidence 逐副本列出 page 与 `Add into BOM`/`Convert to PCB` 原值摘要。 |
| 2 WARN | `0 < k < n`（部分不贴） | `WARN` | 写明 k/n 个副本声明不贴 BOM/不转 PCB，疑为旧符号/互斥符号混放或 BOM 标志不一致，要求核对各副本值与网络并确认 `Add into BOM`。evidence 同 INFO，逐副本列出 page 与原值。 |
| 3 ERROR | `k == 0`（全贴、全未知或未全声明不贴） | `ERROR` | 原封不动使用旧 `message` 与 `evidence`（同页/跨页各自的旧格式），不附加新措辞。 |

`check()` 只把 `severity is not None` 的行经 `finding_from_row` 变成
`Finding`；因此 INFO/WARN/ERROR 都会出现在 `check()` 与 `run_review()` 结果里，
`target_from_subject(name)` 仍能给出 `FindingTarget.component_ref = name`。
`outcomes()` 仍返回包括 OK 行在内的全部 `Outcome`。影响 severity 的边界样例：

| 各副本标志 | 结果 |
| --- | --- |
| 全 `Add into BOM="no"` 或全 `Convert to PCB=False` / `" false "` | INFO |
| 一个 `"no"`、一个 `"yes"`，或一个 `"no"`、另一个未声明 | WARN |
| 一个 `""`、一个 `"no"` | WARN（空串不算不贴） |
| 两个都 `""` | ERROR |
| 两个都 `"yes"`，或都未声明 | ERROR |
| `Add into BOM="yes"` + `Convert to PCB="no"`（另一副本 `"no"`） | WARN，不是 INFO |
| 两副本都是 `Add into BOM="yes"` + `Convert to PCB="no"` | ERROR |

### 3.3 行顺序与 OK 行

行仍按原顺序生成：先 `model.duplicate_designators` 的顺序，再按 sorted
`cross_page_designators`。有任一 finding 行时 `if not rows:` 不触发；全板无重号时
仍只有原「all N designators are unique on this board」OK 行，`check() == []`。

## 4. 调用方

- `DuplicateDesignators.check()`：全部 `OutcomeRule` 调用方与旧测试直接调用；
- `DuplicateDesignators.outcomes()`：四态协议/事实统计调用方；
- `engines.review.BUILTIN_RULES` 中内置实例：`run_review(DesignModel|ProjectModel)`
  每板运行，finding 的 severity 与直接 `check()` 相同；
- `_rows()`：测试与行级调用方，返回 `(Outcome, severity | None)`。

## 5. 与 parser 截断事实的关系

规则不修改 parser，也不修改 `net.pins` / `unproven_nets` / `unproven_reasons`。
parser 对重号仍只把首个放置保留在 `Component`/`net.pins`，第 2+ 副本的引脚不写入
`net.pins`，相应网络仍进入 `unproven_nets`（按 107 的截断原因）。因此：

- INFO/WARN 的 message 仍明确写出「parser 只保留首个 placement，后续副本的网络在
  `unproven_nets`，网表成员并未完整证明」；evidence 只陈述各副本 page 与原始标志值；
- 依赖网络成员的 `NET_MEMBERSHIP_RULES` 仍独立对截断网络拒绝结论（UNKNOWN），
  不会因为重号 finding 降为 INFO/WARN 而改为通过；
- 本批只改变 `conn-duplicate-designators` 的 severity/message，不声称网表逐脚完整，
  也不改变 BOM/装配输出逻辑。

## 6. 基线对比与回退

- 基线 `20d6ed14bce717cf43725fd6cbb01b0d2b14b267`：所有重号固定 ERROR；
- 本批：有 `n >= 2` 个副本 flags 时按上表三档；无 flags/不足 2 个时与原 ERROR 逐字一致。
- 回退：反向应用本批 `connectivity.py` 的 hunk（或让 `_placements_for` 恒返回
  `None`）即恢复旧 ERROR 行为；`duplicate_placement_flags` 字段由前序 shared 批
  保留且变为不被规则读取，无需数据迁移或 schema 变更。

## 7. 兼容矩阵与 negative control

| 场景 | 期望 | 证据 |
| --- | --- | --- |
| 手造/KiCad/`.enet`/per-page 模型 flags 默认 `{}` | 旧 ERROR 原文、evidence 不变 | 新单测；`test_facts_rules.py`、`test_553`、`test_107` 等旧文件零改动全绿 |
| flags 非 dict / 缺 name / 列表 <2 / 含非 dict | 旧 ERROR 原文 | 新单测 |
| 同页重号 flags 全不贴 / 混合 / 全贴 | INFO / WARN / ERROR | 单测 + 真实 `.epro2` 解析→`check()`→`run_review` 端到端 A/B/C |
| 跨页重号（有 flags / 无 flags） | 同三档 / 旧 ERROR | 新单测、`test_553` |
| `cross_board_designators` 有人工 flags | 不报 defect，只 OK 行 | 新单测、`test_553`、`test_040b_boards.py` |
| 552 多单元 `merged_units` | 不进 `duplicate_designators`/flags，不误判 | parser 合同、`test_552_multi_unit_designators.py` 17 个通过 |
| 矛盾标志 / 空串 | 不豁免成 INFO（WARN 或 ERROR） | 新单测、M2 变异先红 |
| 无重号板 | 仅原 OK 行，`check() == []` | 新单测、`test_facts_rules.py` |
| 旧重号断言（无 flags） | 零改动全绿 | 指定回归 11 文件及额外 552 全部通过 |

## 8. 变更与提交卫生

- 因新合同消费 `duplicate_placement_flags`，lead 明确授权只改两个旧测试函数：
  `tests/test_sh1223_dup_flags.py::test_duplicate_rule_output_does_not_change_with_the_field`
  （改名为 `test_duplicate_rule_output_follows_the_three_tiers_with_the_field`）
  和 `tests/test_sh1223_add_into_bom.py::test_duplicate_designator_findings_do_not_change_with_the_new_key`
  （保留函数名，改为三档断言）。两文件其他测试函数未改，且已同步加入白名单。
- 提交说明：`fix(rules): triage duplicate designators by per-placement assembly flags (rev-dup-bom-rule-1223)`。
  仅含合成代号（`BRD_A`/`R1`/`C1`/`板A`），无真实工程代号、板名或保密词。
- 变异验证与实现前红读数见 `mutation.md`。
